//! Machine code that lasts from one run of the program to the next.
//!
//! A program that loads the same scripts each time it starts, as a browser does with those of its extensions, compiles the
//! same functions each time. Here their machine code is kept in a file, and a function gets it at its first call. That is
//! as good as compiling it again: machine code has no addresses in it and tests the types that it goes by. What it does
//! depend on is the function's bytecode, by whose digest it is found, and the program itself, for which the file is
//! marked.

use core::hash::Hasher as _;
use core::ops::Range;
use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::string::{String, ToString};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::{Arc, Mutex, MutexGuard, OnceLock, PoisonError};
use std::vec::Vec;

use j8bytecode::{Code, Constant};
use j8executor::{Helpers, Machine, Nature, Shelf, Site, Source};
use j8framework::ScriptText;
use rustc_hash::FxHasher;
use sha2::{Digest as _, Sha256};

use crate::Executable;
use crate::script::Merged;

type Digest = [u8; 32];

/// What tells the script of a page: a hash of its text, and its length. Some addresses are another one each time. Two scripts under the same would only
/// share a shelf, on which each function is found by its bytecode.
type Key = (u64, usize);

/// Where the files are, and the scripts they are for.
struct Library {
    folder: PathBuf,
    scheme: String,
    shelves: Mutex<HashMap<String, Arc<Kept>>>,
}

static LIBRARY: OnceLock<Library> = OnceLock::new();

/// Keeps the machine code of all scripts whose address begins with `scheme`, such as `extension://`, in `folder`: one file for
/// each host. For scripts that the user installed, as it tells which ones ran. Only the first call counts.
///
/// Whoever can write to the folder can have the program run any code.
pub fn keep(folder: PathBuf, scheme: &str) {
    LIBRARY.get_or_init(|| Library { folder, scheme: scheme.to_string(), shelves: Mutex::default() });
}

/// The machine code of scripts that pages load: those of a site (and installed extensions in
/// sandboxed content processes) are kept from the first visit on so reloads and restarts reuse
/// compiled code immediately.
#[derive(Default)]
struct Again {
    scripts: HashMap<Key, Loads>,
    /// Has the machine code that another process made, once a page loads a script: see [`take_later`].
    ask: Option<Ask>,
    /// What that was, for scripts that were not loaded since.
    given: Option<Given>,
    /// How many scripts were loaded.
    clock: u64,
}

/// Sanderling: fast-path flag set by [`take_later`] so `Kept::find` can hydrate scripts compiled
/// during spare-process warmup (before `take_later` arrived) without locking `AGAIN` on every lookup.
static HAS_ASK: AtomicBool = AtomicBool::new(false);

/// What [`give`] gave in another process.
pub type Bytes = Box<dyn AsRef<[u8]> + Send + Sync>;

/// Gives [`Bytes`], or nothing.
pub type Ask = Box<dyn FnOnce() -> Option<Bytes> + Send>;

/// Machine code that another process made.
struct Given {
    bytes: Bytes,
    /// Where in `bytes` the functions of each script are.
    scripts: Vec<(Key, Range<usize>)>,
}

impl Given {
    fn new(bytes: Bytes) -> Self {
        let all = (*bytes).as_ref();
        let mut scripts = Vec::new();
        let build = build().filter(|build| all.starts_with(*build));
        if build.is_none() {
            std::eprintln!("The machine code of an earlier process is not from this build");
        }
        let mut at = build.map_or(all.len(), |build| build.len());
        while let Some((head, _)) = all.get(at..).and_then(<[u8]>::split_first_chunk::<{ Again::HEAD }>) {
            let (hash, rest) = head.split_first_chunk().expect("8 of 20 bytes");
            let (length, size) = rest.split_first_chunk().expect("8 of 12 bytes");
            let place = at + Again::HEAD..at + Again::HEAD + number(size).expect("4 bytes").0;
            at = place.end;
            if at <= all.len() {
                scripts.push(((u64::from_le_bytes(*hash), u64::from_le_bytes(*length) as usize), place));
            }
        }
        Self { bytes, scripts }
    }
}

struct Loads {
    kept: Arc<Kept>,
    last: u64,
}

impl Again {
    /// So many scripts are remembered. Those that were not loaded for the longest time go.
    const MOST: usize = 512;
    /// And so many of them with compiled machine code.
    // Sanderling: raised from 64 to 128 since 1st-visit scripts now record compiled functions.
    const KEPT: usize = 128;
    /// All that machine code takes no more than this, once the next script with some is loaded.
    const SIZE: usize = 32 << 20;
    /// Shorter ones hardly have functions that are worth it.
    const SHORT: usize = 1000;

    /// Before the functions of a script that another process gets: its key, and how many bytes there are.
    const HEAD: usize = 20;

    fn get() -> MutexGuard<'static, Self> {
        static AGAIN: OnceLock<Mutex<Again>> = OnceLock::new();
        AGAIN.get_or_init(Mutex::default).lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// Sanderling: fetches any machine code offered via [`take_later`] and hydrates shelves that
    /// were already registered before `take_later` ran (e.g. extension content scripts precompiled
    /// during spare-process startup).
    fn hydrate_from_ask(&mut self) {
        let Some(ask) = self.ask.take() else {
            HAS_ASK.store(false, Ordering::Release);
            return;
        };
        HAS_ASK.store(false, Ordering::Release);
        self.given = ask().map(Given::new);
        if self.given.is_none() {
            return;
        }
        let existing: Vec<Key> = self.scripts.keys().copied().collect();
        for existing_key in existing {
            if let Some(parsed) = self.take_given(existing_key)
                && let Some(loads) = self.scripts.get(&existing_key)
            {
                let mut functions = loads.kept.functions();
                let all = functions.all.get_or_insert_with(HashMap::new);
                if let Some(parsed_all) = parsed.all {
                    for (digest, func) in parsed_all {
                        all.entry(digest).or_insert(func);
                    }
                }
                functions.hold();
            }
        }
    }

    fn load(&mut self, key: Key) -> Arc<Kept> {
        self.clock += 1;
        let last = self.clock;
        self.hydrate_from_ask();
        if let Some(loads) = self.scripts.get_mut(&key) {
            loads.last = last;
            let kept = Arc::clone(&loads.kept);
            self.evict_excess();
            return kept;
        }
        // Sanderling: lift the 1st-visit `loose` gate so hot functions compiled on a site's or
        // extension's first visit are recorded into `Again` and persisted via `code_store`.
        let kept = if let Some(functions) = self.take_given(key) {
            Arc::new(Kept { file: None, functions: Mutex::new(functions) })
        } else {
            Arc::new(Kept::for_now())
        };
        self.scripts.insert(key, Loads { kept: Arc::clone(&kept), last });
        self.evict_excess();
        kept
    }

    fn evict_excess(&mut self) {
        // Sanderling: evict scripts with zero compiled code before evicting scripts holding code.
        if self.scripts.len() > Self::MOST
            && !self.make_room(0, |loads| loads.kept.functions().size == 0)
        {
            self.make_room(Self::MOST, |_| true);
        }
        self.make_room(Self::KEPT, |loads| loads.kept.functions().size > 0);
        while self.size() > Self::SIZE {
            if !self.make_room(0, |loads| loads.kept.functions().size > 0) {
                break;
            }
        }
    }

    /// The functions of a script that is loaded for the first time here, if another process made some.
    fn take_given(&mut self, key: Key) -> Option<Functions> {
        let Given { bytes, scripts } = self.given.as_mut()?;
        let (_, place) = scripts.swap_remove(scripts.iter().position(|(of, _)| *of == key)?);
        let all = Kept::parse((**bytes).as_ref().get(place)?)?;
        let mut functions = Functions { all: Some(all), ..Functions::default() };
        functions.hold();
        Some(functions)
    }

    /// See [`give`].
    fn give(&mut self, most: usize) -> Option<Vec<u8>> {
        if !self.scripts.values().any(|loads| loads.kept.functions().new) {
            return None;
        }
        let mut order: Vec<_> = self.scripts.iter().collect();
        order.sort_unstable_by_key(|(_, loads)| core::cmp::Reverse(loads.last));
        let mut all = build()?.to_vec();
        for (&key, loads) in order {
            let mut functions = loads.kept.functions();
            functions.new = false;
            let functions = functions.write(most.saturating_sub(all.len() + Self::HEAD));
            Self::add(&mut all, most, key, &functions);
        }
        // The next page may be one that loads these. None if there is only the mark of the build, as when all noted code is gone.
        if let Some(Given { bytes, scripts }) = &self.given {
            scripts.iter().for_each(|(key, place)| Self::add(&mut all, most, *key, &(**bytes).as_ref()[place.clone()]));
        }
        (all.len() > size_of::<Digest>()).then_some(all)
    }

    fn add(to: &mut Vec<u8>, most: usize, (hash, length): Key, functions: &[u8]) {
        if !functions.is_empty() && to.len() + Self::HEAD + functions.len() <= most {
            to.extend_from_slice(&hash.to_le_bytes());
            to.extend_from_slice(&(length as u64).to_le_bytes());
            to.extend_from_slice(&u32::try_from(functions.len()).unwrap_or(u32::MAX).to_le_bytes());
            to.extend_from_slice(functions);
        }
    }

    /// Of all memory with the code of these scripts. One function keeps what was made at the same time, for other scripts too.
    fn size(&self) -> usize {
        let mut memories = HashMap::new();
        for kept in self.scripts.values().map(|loads| &loads.kept) {
            memories.extend(&kept.functions().memories);
        }
        memories.values().sum()
    }

    /// Leaves `most` of those that `counts` is so for. Returns whether an entry was removed.
    fn make_room(&mut self, most: usize, counts: impl Fn(&Loads) -> bool) -> bool {
        if self.scripts.values().filter(|loads| counts(loads)).count() > most
            && let Some(oldest) = self.scripts.iter().filter(|(_, loads)| counts(loads)).min_by_key(|(_, loads)| loads.last).map(|(&key, _)| key)
        {
            self.scripts.remove(&oldest);
            return true;
        }
        false
    }
}

/// The code of the scripts that belong together with `text` from `address`, if it is to be kept.
pub fn shelf(address: &str, text: &ScriptText) -> Option<Arc<Kept>> {
    // Sanderling: when direct file storage (`LIBRARY`) is configured (e.g. single-process mode),
    // keep matching-scheme scripts (such as `chrome-extension://`) in their own file as before.
    if let Some(library) = LIBRARY.get()
        && let Some(host) = address.strip_prefix(&library.scheme).and_then(|rest| rest.split('/').next())
    {
        // It becomes the name of a file.
        if !(1..=64).contains(&host.len()) || !host.bytes().all(|b| b.is_ascii_alphanumeric()) {
            return None;
        }
        let mut shelves = library.shelves.lock().unwrap_or_else(PoisonError::into_inner);
        let new = || Arc::new(Kept::new(library.folder.join(host).with_extension("code")));
        return Some(Arc::clone(shelves.entry(host.to_string()).or_insert_with(new)));
    }
    // Sanderling: route `http://`, `https://`, and (in sandboxed multiprocess mode where `LIBRARY`
    // is unset) `chrome-extension://` scripts through `Again` / IPC `code_store` from the 1st visit.
    if ["https://", "http://", "chrome-extension://"].iter().any(|scheme| address.starts_with(scheme)) {
        if text.len() < Again::SHORT {
            return None;
        }
        let mut hash = FxHasher::default();
        hash.write(text.read().as_bytes());
        return Some(Again::get().load((hash.finish(), text.len())));
    }
    None
}

/// Writes what is new to the files. This also happens each time there was nothing to compile for a while.
pub fn save() {
    let Some(library) = LIBRARY.get() else { return };
    let shelves: Vec<_> = library.shelves.lock().unwrap_or_else(PoisonError::into_inner).values().cloned().collect();
    for shelf in shelves {
        // Without the file the next run compiles again.
        let _ = shelf.save();
    }
}

/// The machine code that this process has of the scripts of pages, in at most `most` bytes, for [`take_later`] in another process of the same program. What was used
/// last comes first. None if there is nothing new since the last time.
///
/// Another build of the program takes none of it.
pub fn give(most: usize) -> Option<Vec<u8>> {
    Again::get().give(most)
}

/// Takes what [`give`] gave in another process, for the scripts that pages load from now on. `ask` is called when the first one is loaded. A script's code is only
/// read when a page loads that script.
///
/// # Safety
/// It is machine code, which this process will run: it is from the same program on the same machine, and nobody changed it or does so now.
pub unsafe fn take_later(ask: Ask) {
    let mut again = Again::get();
    again.ask = Some(ask);
    HAS_ASK.store(true, Ordering::Release);
}

/// The machine code of the functions that belong together, by the digest of their bytecode.
pub struct Kept {
    /// None if it is only kept while the program runs.
    file: Option<PathBuf>,
    functions: Mutex<Functions>,
}

#[derive(Default)]
struct Functions {
    /// None until the file was read.
    all: Option<HashMap<Digest, Function>>,
    /// Whether there are some that the file does not have.
    new: bool,
    /// Of the code that was made while the program runs.
    size: usize,
    /// Where it is, and how much is there, if there is no file.
    memories: HashMap<usize, usize>,
}

impl Functions {
    /// Accounts for the executable memory held by all parsed functions.
    fn hold(&mut self) {
        self.size = 0;
        self.memories.clear();
        let Self { all: Some(all), size, memories, .. } = self else { return };
        for function in all.values() {
            *size += function.size;
            memories.insert(function.memory.base(), function.memory.bytes().len());
        }
    }

    /// The functions that are still there and were called not too long ago, for [`Kept::parse`], as far as `most` bytes last.
    fn write(&self, most: usize) -> Vec<u8> {
        let mut order: Vec<_> = self.all.iter().flatten().filter(|(_, f)| f.age < Kept::OLD).collect();
        order.sort_unstable_by_key(|&(digest, f)| (f.age, *digest));
        let mut bytes = Vec::new();
        for (digest, f) in order {
            if bytes.len() + 45 + 4 * f.entries.len() + 36 * f.merged.len() + f.size > most {
                break;
            }
            bytes.extend_from_slice(digest);
            bytes.push(f.age + 1);
            for n in [f.entries.len(), f.merged.len(), f.size] {
                bytes.extend_from_slice(&u32::try_from(n).unwrap_or(u32::MAX).to_le_bytes());
            }
            bytes.extend(f.entries.iter().flat_map(|n| n.to_le_bytes()));
            for (pc, digest) in &f.merged {
                bytes.extend_from_slice(&pc.to_le_bytes());
                bytes.extend_from_slice(digest);
            }
            bytes.extend_from_slice(&f.memory.bytes()[f.at..f.at + f.size]);
        }
        bytes
    }
}

struct Function {
    memory: Arc<Executable>,
    /// Where in `memory`.
    at: usize,
    size: usize,
    entries: Box<[u32]>,
    /// The functions merged into it: the instruction that calls, and the digest of the bytecode.
    merged: Box<[(u32, Digest)]>,
    /// How often the file was written since a run called it.
    age: u8,
}

impl Kept {
    /// All the code of one file. One extension's takes one or two megabytes.
    const MOST: usize = 16 << 20;

    /// All that is made of one script of a page.
    // Sanderling: raised from 4 MiB to 16 MiB to match `MOST` and `code_store::MOST_FOR_A_SITE`
    // for large single-bundle apps like Gmail.
    const MOST_FOR_NOW: usize = 16 << 20;

    /// The file loses functions that so many writers of it did not call.
    const OLD: u8 = 8;

    fn new(file: PathBuf) -> Self {
        Self { file: Some(file), functions: Mutex::default() }
    }

    fn for_now() -> Self {
        Self { file: None, functions: Mutex::new(Functions { all: Some(HashMap::new()), ..Functions::default() }) }
    }

    fn functions(&self) -> MutexGuard<'_, Functions> {
        self.functions.lock().unwrap_or_else(PoisonError::into_inner)
    }

    /// The machine code of `source`, and the instructions it can be entered at, which are at `at` in `memory`, for the next run. It has the
    /// functions `merged` in it, as the sites from number `first`.
    #[expect(clippy::too_many_arguments, reason = "the parts of a function's machine code")]
    pub(crate) fn keep(&self, source: &Source, entries: &[u32], first: usize, merged: &[Merged<'_>], memory: &Arc<Executable>, at: usize, size: usize) {
        // No function has that digest, so that nothing is merged at those before.
        let before = std::iter::repeat_n((u32::MAX, [0; 32]), first);
        let merged = before.chain(merged.iter().map(|Merged { called, .. }| (called.pc, digest(&called.source.code, called.source.nature())))).collect();
        let digest = digest(&source.code, source.nature());
        let mut functions = self.functions();
        let Functions { all: Some(all), new, size: sum, memories } = &mut *functions else { return };
        if self.file.is_none() {
            if *sum + size > Self::MOST_FOR_NOW {
                return;
            }
            *sum += size;
            memories.insert(memory.base(), memory.bytes().len());
        }
        if let Some(before) = all.insert(digest, Function { memory: Arc::clone(memory), at, size, entries: entries.into(), merged, age: 0 })
            && self.file.is_none()
        {
            *sum -= before.size;
        }
        *new = true;
    }

    fn save(&self) -> std::io::Result<()> {
        let Some(file) = &self.file else { return Ok(()) };
        let mut functions = self.functions();
        if functions.all.is_none() || !core::mem::take(&mut functions.new) {
            return Ok(());
        }
        let bytes = functions.write(Self::MOST);
        drop(functions);
        let Some(mark) = mark(&bytes) else { return Ok(()) };
        if let Some(folder) = file.parent() {
            fs::create_dir_all(folder)?;
        }
        // Another program may read the file meanwhile, or write to it.
        let part = file.with_extension(std::format!("{}.part", std::process::id()));
        fs::write(&part, [&mark[..], &bytes].concat())?;
        fs::rename(&part, file).inspect_err(|_| {
            let _ = fs::remove_file(&part);
        })
    }

    /// What the file has, if this program wrote it and it is whole.
    fn read(file: &Path) -> Option<HashMap<Digest, Function>> {
        let bytes = fs::read(file).ok()?;
        let (marked, bytes) = bytes.split_first_chunk::<32>()?;
        if mark(bytes)? != *marked {
            return None;
        }
        Self::parse(bytes)
    }

    /// What [`Functions::write`] wrote.
    fn parse(bytes: &[u8]) -> Option<HashMap<Digest, Function>> {
        let mut found = Vec::new();
        let mut rest = bytes;
        while !rest.is_empty() {
            let (digest, after) = rest.split_first_chunk::<32>()?;
            let (&age, after) = after.split_first()?;
            let (entries, after) = number(after)?;
            let (merged, after) = number(after)?;
            let (size, after) = number(after)?;
            let (entries, after) = after.split_at_checked(entries.checked_mul(4)?)?;
            let (merged, after) = after.split_at_checked(merged.checked_mul(36)?)?;
            let (code, after) = after.split_at_checked(size)?;
            let merged = merged.as_chunks::<36>().0.iter().map(|m| Some((number(m)?.0 as u32, *m.last_chunk::<32>()?))).collect::<Option<Box<[_]>>>()?;
            found.push((*digest, age, entries.as_chunks::<4>().0.iter().map(|n| u32::from_le_bytes(*n)).collect::<Box<[u32]>>(), merged, code));
            rest = after;
        }
        let memory = Arc::new(Executable::new(&found.iter().map(|f| f.4).collect::<Vec<_>>())?);
        let mut at = 0;
        let functions = found.into_iter().map(|(digest, age, entries, merged, code)| {
            let function = Function { memory: Arc::clone(&memory), at, size: code.len(), entries, merged, age };
            at += code.len().next_multiple_of(Executable::ALIGN);
            (digest, function)
        });
        Some(functions.collect())
    }
}

impl Shelf for Kept {
    fn find(&self, code: &Code, nature: Nature) -> Option<Machine> {
        // Sanderling: hydrate precompiled shelves if `take_later` arrived after they were created.
        if self.file.is_none() && HAS_ASK.load(Ordering::Acquire) {
            Again::get().hydrate_from_ask();
        }
        let mut functions = self.functions();
        let all = functions.all.get_or_insert_with(|| self.file.as_deref().and_then(Self::read).unwrap_or_default());
        let function = all.get_mut(&digest(code, nature)).filter(|f| f.entries.is_sorted() && f.entries.last().is_some_and(|&last| (last as usize) < code.insns.len()))?;
        function.age = 0;
        let memory = Arc::clone(&function.memory);
        let sites = function.merged.iter().map(|&(pc, merged)| Site::later(pc, Arc::new(move |code: &Code, nature| digest(code, nature) == merged))).collect();
        // SAFETY: a program that is the same one made it for the same bytecode, see `mark` and `digest`.
        unsafe { Machine::new(crate::launcher()?, memory.base() + function.at, &function.entries, sites, Box::new(memory)) }
    }

    fn lasts(&self) -> bool {
        self.file.is_some()
    }

    fn as_any(self: Arc<Self>) -> Arc<dyn core::any::Any + Send + Sync> {
        self
    }
}

fn number(bytes: &[u8]) -> Option<(usize, &[u8])> {
    let (n, rest) = bytes.split_first_chunk::<4>()?;
    Some((u32::from_le_bytes(*n) as usize, rest))
}

/// Of all that the machine code of a function depends on. What the compiler goes by besides, such as how properties were found,
/// the code tests when it runs.
fn digest(code: &Code, nature: Nature) -> Digest {
    let mut all = Vec::with_capacity(16 + code.insns.len() * 8);
    let mut word = |w: u64| all.extend_from_slice(&w.to_le_bytes());
    word(u64::from(code.registers) << 32 | u64::from(code.params));
    word(u64::from(nature.wraps_this) << 1 | u64::from(nature.derived));
    word(code.insns.len() as u64);
    code.insns.iter().for_each(|w| word(w.bits()));
    word(code.handlers.len() as u64);
    for h in &*code.handlers {
        word(u64::from(h.start) << 32 | u64::from(h.end));
        word(u64::from(h.handler));
    }
    for constant in &*code.constants {
        match constant {
            Constant::Number(n) => {
                word(0);
                word(n.to_bits());
            }
            // The names of properties, some of which it treats in their own way.
            Constant::String(s) => word(match &**s {
                "length" => 1,
                "charCodeAt" => 6,
                name if !Source::is_common(name) => 7,
                _ => 2,
            }),
            Constant::Utf16(_) => word(3),
            Constant::JumpTable(cases) => {
                word(4);
                word(cases.len() as u64);
                cases.iter().for_each(|&c| word(u64::from(c)));
            }
            // The interpreter does what needs these.
            _ => word(5),
        }
    }
    Sha256::digest(&all).into()
}

/// What tells this build of the program from others, which can have other helpers at the same places of their table. The program's file can be replaced by a newer
/// one while the program runs, and a process that starts then is of that one. Such a process may be unable to look at the file, so this goes by what is in memory.
fn build() -> Option<&'static Digest> {
    static BUILD: OnceLock<Option<Digest>> = OnceLock::new();
    let make = || {
        let mut all = Sha256::new();
        // The code between compiled functions and the rest: how the compiler makes it, and which places it knows.
        all.update(crate::launcher_code()?.1.bytes());
        let own = [shelf as fn(&'static str, &'static ScriptText) -> _ as usize, mark as fn(_) -> _ as usize, give as fn(_) -> _ as usize];
        let first = own[0];
        own.into_iter().map(|function| function.wrapping_sub(first)).chain(Helpers::distances()).for_each(|n| all.update(n.to_le_bytes()));
        Some(all.finalize().into())
    };
    BUILD.get_or_init(make).as_ref()
}

/// The digest that a file with these bytes begins with. It is another one for another program or another processor.
fn mark(bytes: &[u8]) -> Option<Digest> {
    static PROGRAM: OnceLock<Option<Digest>> = OnceLock::new();
    let program = PROGRAM.get_or_init(|| {
        let file = fs::metadata(std::env::current_exe().ok()?).ok()?;
        let written = file.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()?;
        let isa = crate::isa(true)?;
        let processor: Vec<String> = isa.isa_flags().iter().map(ToString::to_string).collect();
        let text = std::format!("{} {} {} {} {:?}", env!("CARGO_PKG_VERSION"), file.len(), written.as_nanos(), isa.triple(), processor);
        Some(Sha256::digest(text).into())
    });
    Some(Sha256::new().chain_update((*program)?).chain_update(bytes).finalize().into())
}
