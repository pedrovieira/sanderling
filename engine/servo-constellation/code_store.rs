/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Sanderling: machine code of the scripts of sites and installed extensions, persisted safely
//! across processes and browser restarts.
//!
//! A process that runs pages compiles the functions that run often, and ends some time after its
//! last page. Whoever comes back to the site then would wait for the same functions again. So the
//! process gives their code to the browser, which keeps it in an in-memory LRU cache and persists
//! verified blobs atomically on disk under `<data>/code/{sites,ext}/`.
//!
//! This is code that a process runs without a look at it. A page that has taken over its process
//! can put anything here. It must only ever get to processes of the same site or extension, which
//! such a page can harm anyway: [`crate::gateway`] says which site or extension a process is of,
//! and the process has no say in that. The browser never executes the code itself, and validates
//! magic, executable build fingerprint, length, and SHA-256 checksum on every disk read.

use std::collections::{HashMap, HashSet};
use std::fmt;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicBool, AtomicU64, AtomicUsize, Ordering};
use std::sync::{Arc, LazyLock, OnceLock};
use std::time::{SystemTime, UNIX_EPOCH};

use parking_lot::Mutex;
use servo_url::Host;

/// How much there is for one site or extension at most. Processes give no more (`machine_code.rs` in script).
// Sanderling: raised from 4 MiB to 16 MiB to accommodate large apps (e.g. Gmail, LastPass).
pub(crate) const MOST_FOR_A_SITE: usize = 16 << 20;

/// How much there is in RAM for all sites and extensions. Those that were used last stay.
const MOST_IN_MEMORY: usize = 96 << 20;

/// How much there is on disk across `sites/` and `ext/`. Oldest files by mtime are evicted first.
const MOST_ON_DISK: u64 = 256 << 20;

/// Disk file header magic.
const FILE_MAGIC: [u8; 8] = *b"SNDCODE1";

/// Fixed binary header size: 8B magic + 32B build key + 32B payload SHA-256 + 4B payload length.
const HEADER_LEN: usize = 8 + 32 + 32 + 4;

const SITES_SUBDIR: &str = "sites";
const EXT_SUBDIR: &str = "ext";

/// Sanderling: identifies the owner of stored machine code — either a web site (`Host`) or an
/// installed extension (`chrome-extension://<id>`).
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub(crate) enum CodeKey {
    Site(Host),
    Extension(String),
}

impl fmt::Display for CodeKey {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Site(host) => write!(f, "{host}"),
            Self::Extension(id) => write!(f, "chrome-extension://{id}"),
        }
    }
}

static IS_ON: AtomicBool = AtomicBool::new(true);

static GIVEN: AtomicUsize = AtomicUsize::new(0);

static TMP_SEQ: AtomicU64 = AtomicU64::new(0);

static STORE: LazyLock<Mutex<Store>> = LazyLock::new(Default::default);

enum DiskOp {
    Write {
        folder: PathBuf,
        path: PathBuf,
        code: Arc<Vec<u8>>,
    },
    Delete(PathBuf),
    ClearSites {
        folder: PathBuf,
        done: crossbeam_channel::Sender<()>,
    },
    Flush(crossbeam_channel::Sender<()>),
}

static WRITER: OnceLock<Option<crossbeam_channel::Sender<DiskOp>>> = OnceLock::new();

fn writer() -> Option<&'static crossbeam_channel::Sender<DiskOp>> {
    WRITER
        .get_or_init(|| {
            let (tx, rx) = crossbeam_channel::bounded::<DiskOp>(32);
            let spawned = std::thread::Builder::new()
                .name("CodeStoreWriter".to_owned())
                .spawn(move || {
                    for op in rx {
                        match op {
                            DiskOp::Write { folder, path, code } => {
                                if let Some(build) = build_key()
                                    && let Some(encoded) = encode_file(&build, &code)
                                    && write_atomic(&path, &encoded).is_ok()
                                {
                                    evict_disk_lru(&folder, MOST_ON_DISK, &path);
                                }
                            },
                            DiskOp::Delete(path) => {
                                let _ = fs::remove_file(path);
                            },
                            DiskOp::ClearSites { folder, done } => {
                                let _ = fs::remove_dir_all(folder.join(SITES_SUBDIR));
                                let _ = done.send(());
                            },
                            DiskOp::Flush(done) => {
                                let _ = done.send(());
                            },
                        }
                    }
                });
            spawned.ok().map(|_| tx)
        })
        .as_ref()
}

fn delete_disk_file(path: PathBuf) {
    if let Some(Some(tx)) = WRITER.get() {
        let _ = tx.send(DiskOp::Delete(path));
    } else {
        let _ = fs::remove_file(path);
    }
}

#[derive(Default)]
struct Store {
    sites: HashMap<CodeKey, Stored>,
    /// Those that had a process with stored code which crashed. That can be the fault of the code.
    distrusted: HashSet<CodeKey>,
    /// How often something was asked for or put here.
    clock: u64,
    /// Incremented on clears so concurrent disk reads cannot repopulate forgotten entries.
    generation: u64,
    /// Base directory (`<data>/code`) for on-disk persistence under `sites/` and `ext/`.
    folder: Option<PathBuf>,
}

struct Stored {
    code: Arc<Vec<u8>>,
    last: u64,
}

impl Store {
    fn put_arc(&mut self, site: CodeKey, code: Arc<Vec<u8>>) -> Option<Arc<Vec<u8>>> {
        if code.is_empty() || code.len() > MOST_FOR_A_SITE || self.distrusted.contains(&site) {
            return None;
        }
        self.clock += 1;
        let stored = Stored {
            code: Arc::clone(&code),
            last: self.clock,
        };
        self.sites.insert(site, stored);
        while self.size() > MOST_IN_MEMORY {
            let oldest = self.sites.iter().min_by_key(|(_, stored)| stored.last);
            let Some(site) = oldest.map(|(site, _)| site.clone()) else {
                break;
            };
            self.sites.remove(&site);
        }
        Some(code)
    }

    fn put(&mut self, site: CodeKey, code: &[u8]) -> Option<Arc<Vec<u8>>> {
        if code.is_empty() || code.len() > MOST_FOR_A_SITE || self.distrusted.contains(&site) {
            return None;
        }
        // A copy: whoever gave the memory can still write to it.
        self.put_arc(site, Arc::new(code.to_vec()))
    }

    fn size(&self) -> usize {
        self.sites.values().map(|stored| stored.code.len()).sum()
    }

    fn get(&mut self, site: &CodeKey) -> Option<Arc<Vec<u8>>> {
        self.clock += 1;
        let stored = self.sites.get_mut(site)?;
        stored.last = self.clock;
        Some(stored.code.clone())
    }

    fn distrust(&mut self, site: CodeKey) {
        self.sites.remove(&site);
        self.distrusted.insert(site);
    }
}

/// Sanderling: pure-Rust FIPS 180-4 SHA-256 used for file checksums, build-fingerprint hashing,
/// and collision-free, traversal-proof cache filenames without adding crate dependencies.
fn sha256(data: &[u8]) -> [u8; 32] {
    const K: [u32; 64] = [
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
        0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
        0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
        0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
        0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
        0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
        0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
        0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
        0xc67178f2,
    ];

    let mut state: [u32; 8] = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab,
        0x5be0cd19,
    ];

    let compress = |state: &mut [u32; 8], block: &[u8; 64]| {
        let mut w = [0u32; 64];
        for (i, chunk) in block.chunks_exact(4).enumerate() {
            w[i] = u32::from_be_bytes([chunk[0], chunk[1], chunk[2], chunk[3]]);
        }
        for i in 16..64 {
            let s0 = w[i - 15].rotate_right(7) ^ w[i - 15].rotate_right(18) ^ (w[i - 15] >> 3);
            let s1 = w[i - 2].rotate_right(17) ^ w[i - 2].rotate_right(19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16]
                .wrapping_add(s0)
                .wrapping_add(w[i - 7])
                .wrapping_add(s1);
        }
        let [mut a, mut b, mut c, mut d, mut e, mut f, mut g, mut h] = *state;
        for i in 0..64 {
            let s1 = e.rotate_right(6) ^ e.rotate_right(11) ^ e.rotate_right(25);
            let ch = (e & f) ^ ((!e) & g);
            let temp1 = h
                .wrapping_add(s1)
                .wrapping_add(ch)
                .wrapping_add(K[i])
                .wrapping_add(w[i]);
            let s0 = a.rotate_right(2) ^ a.rotate_right(13) ^ a.rotate_right(22);
            let maj = (a & b) ^ (a & c) ^ (b & c);
            let temp2 = s0.wrapping_add(maj);

            h = g;
            g = f;
            f = e;
            e = d.wrapping_add(temp1);
            d = c;
            c = b;
            b = a;
            a = temp1.wrapping_add(temp2);
        }
        let vals = [a, b, c, d, e, f, g, h];
        for (s, v) in state.iter_mut().zip(vals) {
            *s = s.wrapping_add(v);
        }
    };

    let (chunks, rem) = data.as_chunks::<64>();
    for block in chunks {
        compress(&mut state, block);
    }

    let mut tail = [0u8; 128];
    let rem_len = rem.len();
    tail[..rem_len].copy_from_slice(rem);
    tail[rem_len] = 0x80;
    let total_len = if rem_len < 56 { 64 } else { 128 };
    let bit_len = (data.len() as u64).wrapping_mul(8);
    tail[total_len - 8..total_len].copy_from_slice(&bit_len.to_be_bytes());
    let (tail_blocks, _) = tail[..total_len].as_chunks::<64>();
    for block in tail_blocks {
        compress(&mut state, block);
    }

    let mut out = [0u8; 32];
    for (chunk, word) in out.chunks_exact_mut(4).zip(state) {
        chunk.copy_from_slice(&word.to_be_bytes());
    }
    out
}

fn hex_encode(bytes: &[u8; 32]) -> String {
    const HEX: &[u8; 16] = b"0123456789abcdef";
    let mut out = String::with_capacity(64);
    for &b in bytes {
        out.push(HEX[(b >> 4) as usize] as char);
        out.push(HEX[(b & 0x0f) as usize] as char);
    }
    out
}

/// Sanderling: hashes the key into a fixed 64-char hex filename under `sites/` or `ext/` so path
/// traversal and OS-invalid characters are impossible.
fn disk_path(folder: &Path, key: &CodeKey) -> PathBuf {
    let (subdir, raw) = match key {
        CodeKey::Site(host) => (SITES_SUBDIR, format!("site:{host}")),
        CodeKey::Extension(id) => (EXT_SUBDIR, format!("ext:{id}")),
    };
    let hash = hex_encode(&sha256(raw.as_bytes()));
    folder.join(subdir).join(format!("{hash}.bin"))
}

/// Sanderling: binds persisted files to this exact executable build (version, target arch/OS, and
/// binary length + mtime) in addition to `j8cranelift::kept`'s internal `build()` fingerprint.
fn build_key() -> Option<[u8; 32]> {
    static KEY: LazyLock<Option<[u8; 32]>> = LazyLock::new(|| {
        let exe = std::env::current_exe().ok()?;
        let meta = fs::metadata(&exe).ok()?;
        let modified = meta
            .modified()
            .ok()?
            .duration_since(UNIX_EPOCH)
            .ok()?
            .as_nanos();
        let mut buf = Vec::with_capacity(128);
        buf.extend_from_slice(b"SNDCODE1-BUILD\0");
        buf.extend_from_slice(env!("CARGO_PKG_VERSION").as_bytes());
        buf.push(0);
        buf.extend_from_slice(std::env::consts::ARCH.as_bytes());
        buf.push(0);
        buf.extend_from_slice(std::env::consts::OS.as_bytes());
        buf.push(0);
        buf.extend_from_slice(&meta.len().to_le_bytes());
        buf.extend_from_slice(&modified.to_le_bytes());
        if let Some(content) = std::env::var_os("SANDERLING_CONTENT_PROGRAM")
            && let Ok(cmeta) = fs::metadata(&content)
            && let Ok(cmod) = cmeta.modified()
            && let Ok(dur) = cmod.duration_since(UNIX_EPOCH)
        {
            buf.extend_from_slice(&cmeta.len().to_le_bytes());
            buf.extend_from_slice(&dur.as_nanos().to_le_bytes());
        }
        Some(sha256(&buf))
    });
    *KEY
}

fn encode_file(build: &[u8; 32], code: &[u8]) -> Option<Vec<u8>> {
    if code.is_empty() || code.len() > MOST_FOR_A_SITE {
        return None;
    }
    let payload_len = u32::try_from(code.len()).ok()?;
    let digest = sha256(code);
    let mut out = Vec::with_capacity(HEADER_LEN + code.len());
    out.extend_from_slice(&FILE_MAGIC);
    out.extend_from_slice(build);
    out.extend_from_slice(&digest);
    out.extend_from_slice(&payload_len.to_le_bytes());
    out.extend_from_slice(code);
    Some(out)
}

fn decode_file(expected_build: &[u8; 32], bytes: &[u8]) -> Option<Vec<u8>> {
    if bytes.len() < HEADER_LEN {
        return None;
    }
    if bytes[0..8] != FILE_MAGIC || bytes[8..40] != *expected_build {
        return None;
    }
    let len_bytes: [u8; 4] = bytes[72..76].try_into().ok()?;
    let payload_len = u32::from_le_bytes(len_bytes) as usize;
    if payload_len == 0
        || payload_len > MOST_FOR_A_SITE
        || bytes.len() != HEADER_LEN + payload_len
    {
        return None;
    }
    let payload = &bytes[HEADER_LEN..];
    if sha256(payload) != bytes[40..72] {
        return None;
    }
    Some(payload.to_vec())
}

fn write_atomic(path: &Path, data: &[u8]) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let seq = TMP_SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let file_name = path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("code");
    let tmp = path.with_file_name(format!("{file_name}.tmp.{pid}.{seq}"));
    if let Err(err) = fs::write(&tmp, data) {
        let _ = fs::remove_file(&tmp);
        return Err(err);
    }
    if let Err(err) = fs::rename(&tmp, path) {
        let _ = fs::remove_file(&tmp);
        return Err(err);
    }
    Ok(())
}

fn evict_disk_lru(folder: &Path, max_bytes: u64, keep: &Path) {
    let mut entries: Vec<(PathBuf, u64, SystemTime)> = Vec::new();
    let mut total: u64 = 0;
    for subdir in [SITES_SUBDIR, EXT_SUBDIR] {
        let Ok(dir) = fs::read_dir(folder.join(subdir)) else {
            continue;
        };
        for entry in dir.flatten() {
            let path = entry.path();
            if path.extension().and_then(|e| e.to_str()) != Some("bin") {
                continue;
            }
            let Ok(meta) = entry.metadata() else {
                continue;
            };
            if !meta.is_file() {
                continue;
            }
            let len = meta.len();
            let modified = meta.modified().unwrap_or(UNIX_EPOCH);
            total = total.saturating_add(len);
            entries.push((path, len, modified));
        }
    }
    if total <= max_bytes {
        return;
    }
    entries.sort_by_key(|(_, _, modified)| *modified);
    for (path, len, _) in entries {
        if total <= max_bytes {
            break;
        }
        if path == keep {
            continue;
        }
        if fs::remove_file(&path).is_ok() {
            total = total.saturating_sub(len);
        }
    }
}

/// Sanderling: enables persistent on-disk caching under `<folder>/{sites,ext}/` unless stored
/// machine code has been turned off.
pub fn set_code_store_folder(folder: PathBuf) {
    if !IS_ON.load(Ordering::Relaxed) {
        return;
    }
    STORE.lock().folder = Some(folder);
}

/// Sanderling: waits until all queued asynchronous disk writes and deletes have finished.
pub fn flush_code_store() {
    if let Some(Some(tx)) = WRITER.get() {
        let (done_tx, done_rx) = crossbeam_channel::bounded(1);
        if tx.send(DiskOp::Flush(done_tx)).is_ok() {
            let _ = done_rx.recv();
        }
    }
}

pub(crate) fn put(site: CodeKey, code: &[u8]) {
    if !IS_ON.load(Ordering::Relaxed) || code.is_empty() || code.len() > MOST_FOR_A_SITE {
        return;
    }
    let (stored, folder) = {
        let mut store = STORE.lock();
        let Some(stored) = store.put(site.clone(), code) else {
            return;
        };
        (stored, store.folder.clone())
    };
    if let Some(folder) = folder
        && let Some(tx) = writer()
    {
        let path = disk_path(&folder, &site);
        let _ = tx.try_send(DiskOp::Write {
            folder,
            path,
            code: stored,
        });
    }
}

pub(crate) fn get(site: &CodeKey) -> Option<Arc<Vec<u8>>> {
    if !IS_ON.load(Ordering::Relaxed) {
        return None;
    }
    let (folder, generation) = {
        let mut store = STORE.lock();
        if store.distrusted.contains(site) {
            return None;
        }
        if let Some(code) = store.get(site) {
            GIVEN.fetch_add(1, Ordering::Relaxed);
            return Some(code);
        }
        (store.folder.clone()?, store.generation)
    };
    let path = disk_path(&folder, site);
    let raw = fs::read(&path).ok()?;
    let build = build_key()?;
    let Some(payload) = decode_file(&build, &raw) else {
        delete_disk_file(path);
        return None;
    };
    let mut store = STORE.lock();
    if !IS_ON.load(Ordering::Relaxed)
        || store.generation != generation
        || store.distrusted.contains(site)
    {
        return None;
    }
    if let Some(existing) = store.get(site) {
        GIVEN.fetch_add(1, Ordering::Relaxed);
        return Some(existing);
    }
    let code = store.put_arc(site.clone(), Arc::new(payload))?;
    GIVEN.fetch_add(1, Ordering::Relaxed);
    Some(code)
}

/// How many processes got code. For tests.
pub fn processes_with_stored_machine_code() -> usize {
    GIVEN.load(Ordering::Relaxed)
}

/// To be called when a process of this site or extension that got stored code has crashed.
pub(crate) fn distrust(site: CodeKey) {
    let folder = {
        let mut store = STORE.lock();
        store.distrust(site.clone());
        store.folder.clone()
    };
    if let Some(folder) = folder {
        delete_disk_file(disk_path(&folder, &site));
    }
}

/// Forgets the code of all web sites: it says which ones were visited.
/// Sanderling: removes web-site entries from RAM and `<folder>/sites/` on disk while keeping
/// installed extension code under `<folder>/ext/`.
pub fn forget_machine_code() {
    let folder = {
        let mut store = STORE.lock();
        store.generation = store.generation.wrapping_add(1);
        store
            .sites
            .retain(|key, _| matches!(key, CodeKey::Extension(_)));
        store.folder.clone()
    };
    if let Some(folder) = folder {
        if let Some(Some(tx)) = WRITER.get() {
            let (done_tx, done_rx) = crossbeam_channel::bounded(1);
            if tx
                .send(DiskOp::ClearSites {
                    folder,
                    done: done_tx,
                })
                .is_ok()
            {
                let _ = done_rx.recv();
            }
        } else {
            let _ = fs::remove_dir_all(folder.join(SITES_SUBDIR));
        }
    }
}

/// No process gets any code from another one any more.
pub fn turn_off_stored_machine_code() {
    IS_ON.store(false, Ordering::Relaxed);
    {
        let mut store = STORE.lock();
        store.generation = store.generation.wrapping_add(1);
        store.sites.clear();
    }
    forget_machine_code();
}

#[cfg(test)]
#[allow(clippy::unwrap_used)]
mod tests {
    use super::*;

    fn site(name: &str) -> CodeKey {
        CodeKey::Site(Host::Domain(name.to_owned()))
    }

    #[test]
    fn a_site_has_what_was_put_there_last() {
        let mut store = Store::default();
        store.put(site("a.com"), &[1]);
        store.put(site("a.com"), &[2, 3]);
        store.put(site("b.com"), &[4]);
        store.put(site("b.com"), &[]);
        assert_eq!(**store.get(&site("a.com")).unwrap(), [2, 3]);
        assert_eq!(**store.get(&site("b.com")).unwrap(), [4]);
        assert!(store.get(&site("c.com")).is_none());
    }

    #[test]
    fn there_is_room_for_the_sites_that_were_used_last() {
        let mut store = Store::default();
        let large = vec![7; MOST_FOR_A_SITE];
        let sites: Vec<_> = (0..=MOST_IN_MEMORY / MOST_FOR_A_SITE)
            .map(|n| site(&format!("{n}.com")))
            .collect();
        for each in &sites {
            store.put(each.clone(), &large);
            assert!(store.get(&sites[0]).is_some());
        }
        assert!(store.get(&sites[1]).is_none());
        assert!(sites[2..].iter().all(|each| store.get(each).is_some()));
        store.put(site("too-large.com"), &vec![7; MOST_FOR_A_SITE + 1]);
        assert!(store.get(&site("too-large.com")).is_none());
    }

    #[test]
    fn nothing_is_kept_for_a_site_whose_process_crashed() {
        let mut store = Store::default();
        store.put(site("a.com"), &[1]);
        store.distrust(site("a.com"));
        store.put(site("a.com"), &[1]);
        assert!(store.get(&site("a.com")).is_none());
    }

    #[test]
    fn sha256_matches_nist_vectors() {
        assert_eq!(
            hex_encode(&sha256(b"")),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
        assert_eq!(
            hex_encode(&sha256(b"abc")),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(
            hex_encode(&sha256(
                b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"
            )),
            "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
        );
    }

    #[test]
    fn disk_file_roundtrip_and_integrity_checks() {
        let build = sha256(b"build-v1");
        let other_build = sha256(b"build-v2");
        let payload = b"compiled-machine-code-bytes";
        let encoded = encode_file(&build, payload).unwrap();
        assert_eq!(decode_file(&build, &encoded).unwrap(), payload);
        // Different build key must be rejected.
        assert!(decode_file(&other_build, &encoded).is_none());
        // Corrupt magic must be rejected.
        let mut bad_magic = encoded.clone();
        bad_magic[0] ^= 0xff;
        assert!(decode_file(&build, &bad_magic).is_none());
        // Corrupt payload byte must fail SHA-256 check.
        let mut bad_payload = encoded.clone();
        *bad_payload.last_mut().unwrap() ^= 0x01;
        assert!(decode_file(&build, &bad_payload).is_none());
        // Truncated file must be rejected.
        assert!(decode_file(&build, &encoded[..encoded.len() - 1]).is_none());
    }

    #[test]
    fn disk_paths_are_separated_and_traversal_proof() {
        let base = Path::new("code");
        let web = disk_path(base, &site("mail.google.com"));
        let ext = disk_path(base, &CodeKey::Extension("../../etc/passwd".to_owned()));
        assert_eq!(web.parent().unwrap(), base.join(SITES_SUBDIR));
        assert_eq!(ext.parent().unwrap(), base.join(EXT_SUBDIR));
        assert_eq!(web.file_name().unwrap().len(), 68);
        assert_eq!(ext.file_name().unwrap().len(), 68);
    }

    #[test]
    fn disk_atomic_write_and_lru_eviction() {
        let dir = std::env::temp_dir().join(format!(
            "sanderling-code-store-test-{}",
            std::process::id()
        ));
        let _ = fs::remove_dir_all(&dir);
        let build = sha256(b"test-build");
        let a = disk_path(&dir, &site("a.test"));
        let b = disk_path(&dir, &CodeKey::Extension("ext1".to_owned()));
        let bytes = encode_file(&build, &[42u8; 512]).unwrap();
        write_atomic(&a, &bytes).unwrap();
        // Ensure distinct mtime order when possible.
        std::thread::sleep(std::time::Duration::from_millis(20));
        write_atomic(&b, &bytes).unwrap();
        assert!(a.is_file() && b.is_file());
        // Cap below 2 files so oldest (`a`) is evicted while newly written (`b`) stays.
        evict_disk_lru(&dir, bytes.len() as u64, &b);
        assert!(!a.exists());
        assert!(b.is_file());
        let _ = fs::remove_dir_all(&dir);
    }
}
