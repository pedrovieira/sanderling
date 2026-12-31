/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::collections::BTreeMap;
use std::path::PathBuf;
use std::sync::Arc;
use std::time::Duration;

use log::error;
use malloc_size_of_derive::MallocSizeOf;
use rustc_hash::FxHashMap;
use sanderling_store::Store;
use sanderling_store::redb::{Error, ReadableTable, TableDefinition};
use servo_config::pref;
use servo_url::ImmutableOrigin;
use tokio::sync::{Mutex as TokioMutex, RwLock as TokioRwLock};

use crate::http_cache::{
    CacheEntry, CacheKey, CachedResource, HttpCacheAssignment, MemoryCacheLifecycle,
};
use crate::request_filter;

/// Changed for Sanderling: how long entries that went to memory stay in the file. By then, the page
/// that wanted them has most of them, and one transaction deletes all.
const DELETE_AFTER: Duration = Duration::from_secs(5);

/// Changed for Sanderling: this used SQLite. For each entry, its place in the order in which they
/// came, and the size of its data.
const ENTRIES: TableDefinition<&str, (u64, u64)> = TableDefinition::new("entries");
/// The data by the place of the entry, in parts. Large values take up to twice their size in the
/// file.
const DATA: TableDefinition<(u64, u32), &[u8]> = TableDefinition::new("data");
/// With what a page of redb has around it, this fills 64 KiB.
const PART_SIZE: usize = 64 * 1024 - 512;

/// The most memory for what was read, in bytes. An entry goes to memory for good when it is read,
/// so keeping more would not help.
const CACHE_SIZE: usize = 4 * 1024 * 1024;

/// This data structure will be per [`HttpCacheAssignment`]. Currently, we only store HttpCacheAssignment::Public and otherwise return zero.
/// As this data structure stores the state of the cache, no other instance may use the same file.
#[derive(MallocSizeOf)]
struct DiskCacheInner {
    index: DiskCacheIndex,
    /// The places of entries that are in memory now, and are still to be deleted, with their keys.
    taken: FxHashMap<CacheKey, u64>,
    #[ignore_malloc_size_of = "Find a better way"]
    store: Arc<Store>,
    cache_assignment: HttpCacheAssignment,
}

/// Changed for Sanderling: what is in the file, so that nothing has to be looked for there.
#[derive(Default, MallocSizeOf)]
struct DiskCacheIndex {
    /// The place in `by_age` and the size.
    entries: FxHashMap<CacheKey, (u64, usize)>,
    by_age: BTreeMap<u64, CacheKey>,
    next_place: u64,
    /// Of all entries together.
    size: usize,
}

impl DiskCacheIndex {
    fn insert(&mut self, key: CacheKey, place: u64, size: usize) {
        self.remove(&key);
        self.entries.insert(key.clone(), (place, size));
        self.by_age.insert(place, key);
        self.next_place = self.next_place.max(place + 1);
        self.size += size;
    }

    fn remove(&mut self, key: &CacheKey) -> Option<(u64, usize)> {
        let (place, size) = self.entries.remove(key)?;
        self.by_age.remove(&place);
        self.size -= size;
        Some((place, size))
    }

    fn remove_oldest(&mut self) -> Option<(CacheKey, u64)> {
        let (place, key) = self.by_age.first_key_value()?;
        let (place, key) = (*place, key.clone());
        self.remove(&key);
        Some((key, place))
    }
}

impl DiskCacheInner {
    fn open(store: Arc<Store>, cache_assignment: HttpCacheAssignment) -> Result<Self, Error> {
        let change = store.change()?;
        let mut index = DiskCacheIndex::default();
        let mut is_old = false;
        {
            change.open_table(DATA)?;
            for entry in change.open_table(ENTRIES)?.iter()? {
                let (key, entry) = entry?;
                let (place, size) = entry.value();
                let Some(key) = CacheKey::from_text(key.value()) else {
                    is_old = true;
                    break;
                };
                index.insert(key, place, size as usize);
            }
        }
        if is_old {
            // From a version whose keys do not say who may use an entry. Nobody will ask for them.
            index = DiskCacheIndex::default();
            change.delete_table(ENTRIES)?;
            change.delete_table(DATA)?;
            change.open_table(ENTRIES)?;
            change.open_table(DATA)?;
        }
        store.commit(change)?;
        Ok(Self {
            index,
            taken: FxHashMap::default(),
            store,
            cache_assignment,
        })
    }

    fn read(&self, place: u64, size: usize) -> Result<Vec<u8>, Error> {
        let data = self.store.read()?.open_table(DATA)?;
        let mut bytes = Vec::with_capacity(size.min(1 << 26));
        for part in data.range((place, 0)..(place + 1, 0))? {
            bytes.extend_from_slice(part?.1.value());
        }
        Ok(bytes)
    }

    fn write(&self, key: &str, place: u64, data: &[u8]) -> Result<(), Error> {
        let change = self.store.change()?;
        {
            let mut entries = change.open_table(ENTRIES)?;
            let mut parts = change.open_table(DATA)?;
            let before = entries.insert(key, (place, data.len() as u64))?;
            if let Some(before) = before {
                let before = before.value().0;
                parts.retain_in((before, 0)..(before + 1, 0), |_, _| false)?;
            }
            for (number, part) in data.chunks(PART_SIZE).enumerate() {
                parts.insert((place, number as u32), part)?;
            }
        }
        self.store.commit(change)
    }

    fn delete(&self, entries: impl IntoIterator<Item = (CacheKey, u64)>) {
        let mut entries = entries.into_iter().peekable();
        if entries.peek().is_none() {
            return;
        }
        let delete = || -> Result<(), Error> {
            let change = self.store.change()?;
            {
                let mut table = change.open_table(ENTRIES)?;
                let mut data = change.open_table(DATA)?;
                for (key, place) in entries {
                    if let Some(key) = key.to_text() {
                        table.remove(&*key)?;
                    }
                    data.retain_in((place, 0)..(place + 1, 0), |_, _| false)?;
                }
            }
            self.store.commit(change)
        };
        if let Err(error) = delete() {
            error!("Could not delete disk cache entries: {error}");
        }
    }

    fn clear(&self) -> Result<(), Error> {
        let change = self.store.change()?;
        change.delete_table(ENTRIES)?;
        change.delete_table(DATA)?;
        change.open_table(ENTRIES)?;
        change.open_table(DATA)?;
        self.store.commit_now(change)
    }

    fn delete_taken(&mut self) {
        let taken = std::mem::take(&mut self.taken);
        self.delete(taken);
    }
}

#[derive(MallocSizeOf)]
/// A struct representing the disk cache.
pub(crate) struct DiskCache {
    path: PathBuf,
    max_size: usize,
    // the non constant data.
    inner: TokioMutex<DiskCacheInner>,
}

/// Get the storage path out of `network_http_disk_cache` preference and `temporary_storage` option.
fn storage_dir() -> Option<PathBuf> {
    let disk_storage_path = pref!(network_http_disk_cache);
    match (
        servo_config::opts::get().temporary_storage,
        disk_storage_path.is_empty(),
    ) {
        (false, false) => Some(disk_storage_path.into()),
        (true, true) => {
            let tmp_dir = tempfile::tempdir().unwrap();
            let mut path = tmp_dir.path().to_path_buf();
            path.set_file_name("cache.redb");
            Some(path)
        },
        (true, false) => {
            error!(
                "Temporary storage cannot be set with explicit disk storage path. Disabling http_disk_cache"
            );
            None
        },
        (false, true) => None,
    }
}

impl DiskCache {
    /// Creates a new [`DiskCache`] if the preference if set.
    pub(crate) fn new(
        cache_assignment: HttpCacheAssignment,
    ) -> (Option<Arc<DiskCache>>, MemoryCacheLifecycle) {
        // For private browsing we currently do not want to store any disk cache.
        let disk_cache_path = storage_dir();

        if let Some(disk_cache_path) = disk_cache_path &&
            cache_assignment == HttpCacheAssignment::Public
        {
            let Ok(max_disk_cache_size) = pref!(network_http_disk_cache_size).try_into() else {
                return (None, MemoryCacheLifecycle::empty());
            };

            // Changed for Sanderling: without the file, the browser still starts.
            let inner = Store::open_cache(&disk_cache_path, CACHE_SIZE)
                .and_then(|store| DiskCacheInner::open(store, cache_assignment));
            let inner = match inner {
                Ok(inner) => inner,
                Err(error) => {
                    error!("Could not open disk cache: {error}");
                    return (None, MemoryCacheLifecycle::empty());
                },
            };
            let disk_cache_data = std::sync::Arc::new(DiskCache {
                inner: TokioMutex::new(inner),
                path: disk_cache_path,
                max_size: max_disk_cache_size,
            });

            (
                Some(disk_cache_data.clone()),
                MemoryCacheLifecycle {
                    disk_cache: Some(disk_cache_data),
                },
            )
        } else {
            (None, MemoryCacheLifecycle::empty())
        }
    }

    /// Restores a cache entry from the disk if it exists, and removes it there.
    #[servo_tracing::instrument(skip(self))]
    pub(crate) async fn get(
        self: &Arc<Self>,
        key: CacheKey,
    ) -> Option<Arc<TokioRwLock<Vec<CachedResource>>>> {
        let bytes = {
            // Added for Sanderling, against pages that use the disk to get into the local network.
            // An entry that may not be used is not loaded, and goes.
            let mut inner = self.inner.lock().await;
            let (place, size) = inner.index.remove(&key)?;
            if !request_filter::check_kept(key.url()) {
                inner.delete([(key, place)]);
                return None;
            }
            let _span = profile_traits::trace_span!("query disk cache").entered();
            let bytes = inner.read(place, size).ok();
            if inner.taken.is_empty() {
                let this = self.clone();
                tokio::spawn(async move {
                    tokio::time::sleep(DELETE_AFTER).await;
                    this.inner.lock().await.delete_taken();
                });
            }
            inner.taken.insert(key, place);
            bytes?
        };
        let _span = profile_traits::trace_span!("deserialize cache request").entered();
        let Ok(value) = postcard::from_bytes(&bytes) else {
            error!("Could not deserialize cached resource");
            return None;
        };
        let deserialized_vec_cached_response = std::sync::Arc::new(TokioRwLock::new(value));

        Some(deserialized_vec_cached_response)
    }

    /// Stores a [`CacheEntry`]` to disk.
    #[servo_tracing::instrument(skip(self))]
    pub(crate) async fn store(&self, key: CacheKey, entry: CacheEntry) {
        // Added for Sanderling.
        if !request_filter::may_keep(key.url()) {
            return;
        }
        let Some(text) = key.to_text() else {
            return;
        };
        let entry = entry.read().await;
        let data_to_serialize: Vec<&CachedResource> = entry
            .iter()
            .filter(|cached_resource| cached_resource.may_be_saved())
            .collect();
        let Ok(data) = postcard::to_stdvec(&*data_to_serialize) else {
            error!("Could not deserialize value");
            return;
        };

        {
            let mut inner = self.inner.lock().await;
            let place = inner.index.next_place;
            // This also replaces what was there with the same key.
            match inner.write(&text, place, &data) {
                Ok(()) => {
                    inner.taken.remove(&key);
                    inner.index.insert(key, place, data.len());
                },
                Err(error) => error!("Could not insert cache data: {error}"),
            }
        }
        self.delete_until_cache_size().await;
    }

    /// Deletes data from the cache until the size is <= max_size
    #[servo_tracing::instrument(skip(self))]
    async fn delete_until_cache_size(&self) {
        let mut inner = self.inner.lock().await;
        let mut to_delete = vec![];
        while self.max_size < inner.index.size &&
            let Some(entry) = inner.index.remove_oldest()
        {
            to_delete.push(entry);
        }
        inner.delete(to_delete);
    }

    /// Deletes the entries that are in memory, when the browser closes, and saves the rest.
    pub(crate) async fn delete_taken(&self) {
        let mut inner = self.inner.lock().await;
        inner.delete_taken();
        if let Err(error) = inner.store.save() {
            error!("Could not save disk cache: {error}");
        }
        inner.store.compact();
    }

    /// Removes every disk-cached entry whose URL has the given origin, for the
    /// Clear-Site-Data `cache` directive.
    pub(crate) async fn delete_for_origin(&self, origin: &ImmutableOrigin) {
        let mut inner = self.inner.lock().await;
        let matching: Vec<(CacheKey, u64)> = inner
            .index
            .entries
            .iter()
            .filter(|(key, _)| key.url().origin() == *origin)
            .map(|(key, (place, _))| (key.clone(), *place))
            .collect();
        for (key, _) in &matching {
            inner.index.remove(key);
        }
        inner.delete(matching);
    }

    /// Clears the disk cache.
    /// Should only be called in sync context and will panic.
    #[servo_tracing::instrument(skip(self))]
    pub(crate) fn clear(&self) {
        let mut inner = self.inner.blocking_lock();
        if let Err(error) = inner.clear() {
            error!("Could not clear disk cache: {error}");
        }
        inner.index = DiskCacheIndex::default();
        inner.taken.clear();
    }
}
