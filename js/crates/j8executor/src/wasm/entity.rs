use alloc::boxed::Box;
use alloc::sync::Arc;
use alloc::vec::Vec;
use core::cell::UnsafeCell;
use core::sync::atomic::{AtomicBool, AtomicU32, AtomicU64};

use j8bytecode::{WasmGlobalType, WasmHandler, WasmMemoryType, WasmModule, WasmTableType};
use j8framework::paragc::{Tlab, WORD_POINTER_MIN, word_pointer};
use j8framework::{Collect, ExternalCharge, GcSlot, IsoCell, Layout, Mutation, ScopeLocal, SharedMemory, Static, WordSlot, gc_from_raw};
use j8lockfree::{AtomicRefCell, OnceBox};

use super::gc::WasmObject;
use super::types::Types;
use super::{WasmMachine, WasmTrap};

pub const OBJECT_TAG: u64 = 0xFFFE << 48;
const TAG_MASK: u64 = 0xFFFF << 48;

/// A function's code as the interpreter runs it.
pub struct Code {
    pub code: j8bytecode::Code,
    pub handlers: Box<[WasmHandler]>,
    /// Parameter and result values; a `v128` is one value in two registers.
    pub params: u32,
    pub results: u32,
    pub registers: u32,
    /// Result words: the most a `retn` returns.
    pub outputs: u32,
    pub memory64: Option<bool>,
    /// Imported functions of the module.
    pub imports: u32,
    /// The module's machine entries (`WasmCompiled::entries`), by defined function. Shared: a thread that compiles this may note its entry when the
    /// module is gone.
    entries: Arc<[AtomicU64]>,
    /// The type of each global of the module.
    pub globals: Arc<[j8bytecode::WasmValType]>,
    /// The types of the module.
    pub types: Arc<[WasmTypeOf]>,
    /// Which of `entries` is this function's, if it is a defined function.
    entry: Option<usize>,
    /// The machine code, once compiled (zero entries if it could not be).
    pub machine: OnceBox<WasmMachine>,
    /// What keeps the machine code.
    pub memory: OnceBox<super::jit::WasmMemoryOwner>,
    /// Whether a JIT is to say when it has the machine code.
    pub asked: AtomicBool,
    pub calls: AtomicU32,
    pub loops: AtomicU32,
}

impl Code {
    fn new(f: &j8bytecode::WasmFunction, memory64: Option<bool>, imports: u32, of: &WasmCompiled, index: Option<usize>) -> Self {
        let outputs = f.code.insns.iter().filter(|w| w.op() == Some(j8bytecode::Op::ReturnN)).map(|w| u32::from(w.b())).max().unwrap_or(0);
        Self {
            code: f.code.clone(),
            handlers: f.handlers.clone(),
            params: f.params,
            results: f.results,
            registers: u32::from(f.code.registers),
            outputs,
            memory64,
            imports,
            entries: Arc::clone(&of.entries),
            globals: Arc::clone(&of.globals),
            types: Arc::clone(&of.types),
            entry: index.and_then(|i| i.checked_sub(imports as usize)),
            machine: OnceBox::default(),
            memory: OnceBox::default(),
            asked: AtomicBool::new(false),
            calls: AtomicU32::new(0),
            loops: AtomicU32::new(0),
        }
    }

    /// The word holding this function's machine entry, which calls from machine code read.
    pub fn entry(&self) -> Option<&AtomicU64> {
        self.entries.get(self.entry?)
    }

    /// Where the machine entries of the module's functions are, for machine code: they stay there as long as this does.
    pub fn entries(&self) -> u64 {
        self.entries.as_ptr() as usize as u64
    }
}

pub struct WasmCompiled {
    pub module: WasmModule,
    code: Box<[OnceBox<Arc<Code>>]>,
    inits: Box<[OnceBox<Arc<Code>>]>,
    /// The machine entry of each defined function, zero until it has one.
    entries: Arc<[AtomicU64]>,
    imports: u32,
    /// The type of each global, imported ones first.
    globals: Arc<[j8bytecode::WasmValType]>,
    types: Arc<[WasmTypeOf]>,
}

/// A type of a module.
pub struct WasmTypeOf {
    pub sub: j8bytecode::WasmSubType,
    /// How many types it is below.
    pub depth: usize,
}

impl From<WasmModule> for WasmCompiled {
    fn from(module: WasmModule) -> Self {
        let code = module.functions.iter().map(|_| OnceBox::default()).collect();
        let inits = module.inits.iter().map(|_| OnceBox::default()).collect();
        // The imported functions come first in `functions`.
        let imported = module.imports.iter().filter(|i| matches!(i.kind, j8bytecode::WasmImportKind::Func(_))).count();
        let entries = module.functions.iter().skip(imported).map(|_| AtomicU64::new(0)).collect();
        let imports = u32::try_from(imported).unwrap_or(u32::MAX);
        let imported = module.imports.iter().filter_map(|i| if let j8bytecode::WasmImportKind::Global(g) = &i.kind { Some(g.content) } else { None });
        let globals = imported.chain(module.globals.iter().map(|g| g.ty.content)).collect();
        let mut types: Vec<WasmTypeOf> = Vec::with_capacity(module.types.len());
        for sub in &module.types {
            // A supertype comes first.
            let depth = sub.supertype.and_then(|s| types.get(s as usize)).map_or(0, |s| s.depth + 1);
            types.push(WasmTypeOf { sub: sub.clone(), depth });
        }
        Self { module, code, inits, entries, imports, globals, types: types.into() }
    }
}

impl WasmCompiled {
    fn memory64(&self) -> Option<bool> {
        let imported = self.module.imports.iter().find_map(|i| if let j8bytecode::WasmImportKind::Memory(m) = i.kind { Some(m) } else { None });
        imported.or_else(|| self.module.memories.first().copied()).map(|m| m.memory64)
    }

    pub fn code(&self, index: u32) -> Arc<Code> {
        Arc::clone(self.code_here(index))
    }

    /// As [`Self::code`], which stays as long as this.
    pub fn code_here(&self, index: u32) -> &Arc<Code> {
        self.code[index as usize].get_or_init(|| Arc::new(Code::new(&self.module.functions[index as usize], self.memory64(), self.imports, self, Some(index as usize))))
    }

    pub fn init(&self, index: u32) -> Arc<Code> {
        self.inits[index as usize].get_or_init(|| Arc::new(Code::new(&self.module.inits[index as usize], self.memory64(), self.imports, self, None))).clone()
    }
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmTypes(pub Static<Arc<AtomicRefCell<Types>>>);

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmCells<'scope>(pub Box<[WordSlot<'scope>]>);

impl<'scope> WasmCells<'scope> {
    pub fn alloc(mc: &Mutation<'scope>, words: impl IntoIterator<Item = u64>) -> ScopeLocal<'scope, Self> {
        mc.alloc(Self(words.into_iter().map(WordSlot::new).collect()))
    }
}

#[derive(Collect)]
#[collect(no_drop)]
#[repr(C)]
pub struct WasmFunc<'scope> {
    pub canon: u32,
    pub index: u32,
    pub instance: GcSlot<'scope, WasmInstance<'scope>>,
    pub host: WordSlot<'scope>,
    pub js: WordSlot<'scope>,
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmTable<'scope> {
    pub ty: Static<WasmTableType>,
    pub cells: GcSlot<'scope, WasmCells<'scope>>,
    pub js: WordSlot<'scope>,
}

impl<'scope> WasmTable<'scope> {
    pub fn cells(&self) -> &'scope [WordSlot<'scope>] {
        self.cells.get().map_or(&[], |c| &c.get().0)
    }

    pub fn index(&self, v: u64) -> u64 {
        if self.ty.table64 { v } else { v & u64::from(u32::MAX) }
    }
}

impl WasmFunc<'_> {
    /// For machine code.
    pub const INDEX: i32 = core::mem::offset_of!(WasmFunc<'static>, index) as i32;
    pub const INSTANCE: i32 = core::mem::offset_of!(WasmFunc<'static>, instance) as i32;
    pub const CANON: i32 = core::mem::offset_of!(WasmFunc<'static>, canon) as i32;
}

/// Where machine code finds the elements of a table.
pub struct WasmTableLayout;

impl WasmTableLayout {
    /// The address of the list of tables in an instance.
    pub const TABLES: i32 = core::mem::offset_of!(WasmInstance<'static>, tables) as i32;
    /// Its elements in a table.
    pub const CELLS: i32 = core::mem::offset_of!(WasmTable<'static>, cells) as i32;
    /// The address of the first in these, and their number.
    pub const FIRST: i32 = core::mem::offset_of!(WasmCells<'static>, 0) as i32;
    pub const COUNT: i32 = Self::FIRST + 8;
}

const _: () = {
    // The two parts of a slice's address come in this order.
    // SAFETY: the second is a number, whatever the first is.
    let [_, count] = unsafe { core::mem::transmute::<&[u8], [core::mem::MaybeUninit<usize>; 2]>(&[0; 3]) };
    // SAFETY: as above.
    assert!(unsafe { count.assume_init() } == 3);
    assert!(size_of::<WordSlot<'static>>() == 8 && (size_of::<GcSlot<'static, WasmTable<'static>>>() == 8 || !j8framework::Layout::PLAIN_WRITES));
};

/// A linear memory's bytes, counted in its heap's use by `charge` for as long as they live (buffer views share them).
pub struct Bytes {
    data: Held,
    charge: UnsafeCell<ExternalCharge>,
}

enum Held {
    /// By one thread, which moves them to have more.
    Own(UnsafeCell<Vec<u8>>),
    /// By memories of several threads.
    Shared(Arc<SharedMemory>),
}

unsafe impl Send for Bytes {}

unsafe impl Sync for Bytes {}

impl Bytes {
    #[expect(clippy::mut_from_ref, reason = "linear memory belongs to its isolate's single thread, like IsoCell; no two slices are held at once")]
    /// The bytes. Other threads may read and write those of a shared memory at any time, which gives the page wrong numbers if it does not order them itself:
    /// look at each byte once, and never decide by what a byte was a moment ago.
    pub fn slice(&self) -> &mut [u8] {
        match &self.data {
            // SAFETY: of this thread only.
            Held::Own(data) => unsafe { &mut *data.get() },
            // SAFETY: they have memory for as long as `self` lives, and never move.
            Held::Shared(memory) => unsafe { core::slice::from_raw_parts_mut(memory.ptr().as_ptr(), memory.len()) },
        }
    }

    /// The memory, if other threads can have it too.
    pub fn shared(&self) -> Option<&Arc<SharedMemory>> {
        if let Held::Shared(memory) = &self.data { Some(memory) } else { None }
    }

    /// Grow by `by` bytes, counting them with `more`. The length before, or None, and nothing changed, when there is no memory for them or the length
    /// would be above `most`.
    pub fn grow(&self, by: usize, most: usize, more: ExternalCharge) -> Option<usize> {
        let old = match &self.data {
            Held::Own(data) => {
                // SAFETY: of this thread only.
                let data = unsafe { &mut *data.get() };
                let old = data.len();
                let len = old.checked_add(by).filter(|&len| len <= most)?;
                data.try_reserve_exact(by).ok()?;
                data.resize(len, 0);
                old
            }
            // It has a maximum itself, which is the same for all threads.
            Held::Shared(memory) => memory.grow_by(by)?,
        };
        // SAFETY: of this thread only.
        unsafe { &mut *self.charge.get() }.merge(more);
        Some(old)
    }
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmMemory<'scope> {
    pub ty: Static<WasmMemoryType>,
    pub bytes: Static<Arc<Bytes>>,
    pub buffer: WordSlot<'scope>,
    pub js: WordSlot<'scope>,
}

impl WasmMemory<'_> {
    /// The bytes a memory of type `ty` starts with (None past the address space).
    pub fn initial_bytes(ty: WasmMemoryType) -> Option<usize> {
        usize::try_from(ty.limits.min.checked_mul(1 << ty.page_size_log2)?).ok()
    }

    /// How many bytes a memory of type `ty` may have at most.
    pub fn most_bytes(ty: WasmMemoryType) -> usize {
        let most = if ty.page_size_log2 == 16 { super::MAX_PAGES } else { u64::from(u32::MAX) };
        let pages = ty.limits.max.unwrap_or(u64::MAX).min(most);
        usize::try_from(u128::from(pages) << ty.page_size_log2).unwrap_or(usize::MAX)
    }

    /// A memory of type `ty`, its bytes counted by `charge` (for [`WasmMemory::initial_bytes`]); None when there is no memory for them. Other threads can
    /// have one that is `shared`, which only does something if `ty` says so too.
    pub fn new(ty: WasmMemoryType, shared: bool, charge: ExternalCharge) -> Option<Self> {
        let n = Self::initial_bytes(ty)?;
        let data = if shared && ty.shared {
            Held::Shared(SharedMemory::new(n, Some(Self::most_bytes(ty)))?)
        } else {
            let mut data = Vec::new();
            data.try_reserve_exact(n).ok()?;
            data.resize(n, 0);
            Held::Own(UnsafeCell::new(data))
        };
        Some(Self::with(ty, data, charge))
    }

    /// This thread's entrance to the memory `shared` of type `ty`. Whoever made it counts its bytes.
    pub fn of_shared(ty: WasmMemoryType, shared: Arc<SharedMemory>, nothing: ExternalCharge) -> Self {
        Self::with(ty, Held::Shared(shared), nothing)
    }

    fn with(ty: WasmMemoryType, data: Held, charge: ExternalCharge) -> Self {
        let bytes = Bytes { data, charge: UnsafeCell::new(charge) };
        Self { ty: Static(ty), bytes: Static(Arc::new(bytes)), buffer: WordSlot::new(0), js: WordSlot::new(0) }
    }

    pub fn data(&self) -> &mut [u8] {
        self.bytes.slice()
    }

    pub fn index(&self, v: u64) -> u64 {
        if self.ty.memory64 { v } else { v & u64::from(u32::MAX) }
    }

    pub fn pages(&self) -> u64 {
        u64::try_from(self.data().len()).unwrap_or(0) >> self.ty.page_size_log2
    }

    pub fn address(&self, addr: u64, offset: u64, size: usize) -> Result<usize, WasmTrap> {
        let ea = u128::from(self.index(addr)) + u128::from(offset);
        if ea + size as u128 > self.data().len() as u128 {
            return Err(WasmTrap::OutOfBoundsMemory);
        }
        usize::try_from(ea).map_err(|_| WasmTrap::OutOfBoundsMemory)
    }
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmGlobal<'scope> {
    pub ty: Static<WasmGlobalType>,
    pub value: IsoCell<u64>,
    pub high: IsoCell<u64>,
    pub cell: WordSlot<'scope>,
    pub js: WordSlot<'scope>,
}

impl<'scope> WasmGlobal<'scope> {
    pub fn new(ty: WasmGlobalType, v: (u64, u128)) -> Self {
        let mut g = Self { ty: Static(ty), value: IsoCell::new(0), high: IsoCell::new(0), cell: WordSlot::new(0), js: WordSlot::new(0) };
        if g.is_ref() {
            g.cell.set_mut(v.0);
        } else {
            g.store(v);
        }
        g
    }

    fn store(&self, (s, v): (u64, u128)) {
        if self.ty.content == j8bytecode::WasmValType::V128 {
            self.value.set(u64::try_from(v & u128::from(u64::MAX)).unwrap_or(0));
            self.high.set(u64::try_from(v >> u64::BITS).unwrap_or(0));
        } else {
            self.value.set(s);
        }
    }

    fn is_ref(&self) -> bool {
        matches!(self.ty.content, j8bytecode::WasmValType::Ref(_))
    }

    /// Where its word is, for machine code; 0 for a vector, which has two.
    fn word(&self) -> u64 {
        match self.ty.content {
            j8bytecode::WasmValType::V128 => 0,
            j8bytecode::WasmValType::Ref(_) => (&raw const self.cell) as usize as u64,
            _ => self.value.as_ptr() as usize as u64,
        }
    }

    pub fn get(&self) -> (u64, u128) {
        if self.is_ref() {
            (self.cell.get(), 0)
        } else if self.ty.content == j8bytecode::WasmValType::V128 {
            let lo = self.value.get();
            (lo, u128::from(lo) | (u128::from(self.high.get()) << u64::BITS))
        } else {
            (self.value.get(), 0)
        }
    }

    pub fn set(&self, mc: &Mutation<'scope>, (s, v): (u64, u128)) {
        if self.is_ref() {
            self.cell.set(mc.gc_scope(), s);
        } else {
            self.store((s, v));
        }
    }
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmTag<'scope> {
    pub canon: u32,
    pub js: WordSlot<'scope>,
}

#[derive(Collect)]
#[collect(no_drop)]
pub struct WasmInstance<'scope> {
    pub module: Static<Arc<WasmCompiled>>,
    pub types: Static<Box<[u32]>>,
    /// The same for machine code, with what it makes structs by.
    pub makes: Static<Box<[Make]>>,
    /// Where the words of the globals are, 0 for a vector: right as long as nothing was collected since that generation ([`Mutation::generation`]).
    pub cells: Static<Box<[IsoCell<u64>]>>,
    pub cells_of: IsoCell<u64>,
    pub funcs: Box<[GcSlot<'scope, WasmFunc<'scope>>]>,
    pub tables: Box<[GcSlot<'scope, WasmTable<'scope>>]>,
    pub memories: Box<[GcSlot<'scope, WasmMemory<'scope>>]>,
    pub globals: Box<[GcSlot<'scope, WasmGlobal<'scope>>]>,
    pub tags: Box<[GcSlot<'scope, WasmTag<'scope>>]>,
    pub elems: Box<[GcSlot<'scope, WasmCells<'scope>>]>,
    pub data: Box<[IsoCell<bool>]>,
    pub js: WordSlot<'scope>,
}

/// A type of a module in an instance, as machine code sees it.
#[repr(C)]
pub struct Make {
    /// What its objects have in [`WasmObject::HEAD`] and in [`WasmObject::LEN`], and its number alone.
    pub head: u32,
    pub map: u32,
    pub id: u32,
    _none: u32,
    /// The two words before a struct of the type, once there was one that is small enough.
    before: [IsoCell<u64>; 2],
}

impl Make {
    pub fn new(id: u32, layout: &super::types::Layout) -> Self {
        Self { head: WasmObject::head_of(id, layout), map: layout.map, id, _none: 0, before: [const { IsoCell::new(0) }; 2] }
    }

    pub const HEAD: i32 = 0;
    pub const ID: i32 = 8;
    pub const BEFORE: i32 = 16;
    pub const SIZE: i32 = size_of::<Self>() as i32;
}

macro_rules! entity {
    ($($name:ident: $field:ident -> $ty:ident;)*) => {
        impl<'scope> WasmInstance<'scope> {
            $(
                pub fn $name(&self, i: impl TryInto<usize>) -> &'scope $ty<'scope> {
                    let i = i.try_into().unwrap_or(usize::MAX);
                    self.$field[i].get().unwrap_or_else(|| unreachable!("{} {i} is set during instantiation", stringify!($name))).get()
                }
            )*
        }
    };
}

entity! {
    func: funcs -> WasmFunc;
    table: tables -> WasmTable;
    memory: memories -> WasmMemory;
    global: globals -> WasmGlobal;
    tag: tags -> WasmTag;
}

impl<'scope> WasmInstance<'scope> {
    pub fn elem(&self, i: impl TryInto<usize>) -> &'scope [WordSlot<'scope>] {
        let i = i.try_into().unwrap_or(usize::MAX);
        self.elems[i].get().map_or(&[], |c| &c.get().0)
    }

    pub fn data(&self, i: impl TryInto<usize>) -> &[u8] {
        let i = i.try_into().unwrap_or(usize::MAX);
        if self.data[i].get() { &[] } else { &self.module.module.data[i].bytes }
    }

    pub fn ty(&self, i: impl TryInto<usize>) -> u32 {
        self.types[i.try_into().unwrap_or(usize::MAX)]
    }

    /// `w` is a struct of type `ty` that was just made: machine code can make more like it.
    pub fn made(&self, ty: usize, w: u64) {
        let Some(make) = self.makes.get(ty).filter(|make| Layout::PLAIN_WRITES && make.before[1].get() == 0) else { return };
        let Some(p) = word_pointer(w) else { return };
        // SAFETY: it was allocated last, and has only what it has from there.
        let Some(image) = (unsafe { Tlab::image(p) }) else { return };
        if let [size, methods, ..] = image {
            // SAFETY: every object has these two.
            make.before[0].set(unsafe { size.assume_init() });
            make.before[1].set(unsafe { methods.assume_init() });
        }
    }

    /// Where the words of the globals are, for machine code.
    pub fn cells(&self, mc: &Mutation<'scope>) -> u64 {
        let now = mc.generation();
        if self.cells_of.get() != now {
            for (cell, g) in self.cells.iter().zip(&self.globals) {
                cell.set(g.get().map_or(0, |g| g.get().word()));
            }
            // What is before an object says how the collector sees it, and that changes with each collection.
            for make in &*self.makes {
                make.before[1].set(0);
            }
            if self.globals.iter().all(|g| g.get().is_some()) {
                self.cells_of.set(now);
            }
        }
        self.cells.as_ptr() as usize as u64
    }
}

pub struct Ptr;

impl Ptr {
    pub fn of<T>(p: ScopeLocal<'_, T>) -> u64 {
        OBJECT_TAG | u64::try_from(p.as_ptr().expose_provenance()).unwrap_or(0)
    }

    pub fn is_wasm(w: u64) -> bool {
        w >= WORD_POINTER_MIN && w & TAG_MASK == OBJECT_TAG
    }

    pub fn get<'scope, T>(w: u64) -> Option<&'scope T> {
        if !Self::is_wasm(w) {
            return None;
        }
        word_pointer(w).map(|p| unsafe { gc_from_raw::<T>(p.cast()) }.get())
    }

    pub fn local<'scope, T>(w: u64) -> Option<ScopeLocal<'scope, T>> {
        if !Self::is_wasm(w) {
            return None;
        }
        word_pointer(w).map(|p| unsafe { gc_from_raw::<T>(p.cast()) })
    }
}

j8framework::paragc::brand!(pub CellsBrand = for<'heap, 'scope> WasmCells<'scope>);
j8framework::paragc::brand!(pub TypesBrand = for<'heap, 'scope> WasmTypes);
j8framework::paragc::brand!(pub InstanceBrand = for<'heap, 'scope> WasmInstance<'scope>);
j8framework::paragc::brand!(pub FuncBrand = for<'heap, 'scope> WasmFunc<'scope>);
j8framework::paragc::brand!(pub TableBrand = for<'heap, 'scope> WasmTable<'scope>);
j8framework::paragc::brand!(pub MemoryBrand = for<'heap, 'scope> WasmMemory<'scope>);
j8framework::paragc::brand!(pub GlobalBrand = for<'heap, 'scope> WasmGlobal<'scope>);
j8framework::paragc::brand!(pub TagBrand = for<'heap, 'scope> WasmTag<'scope>);
