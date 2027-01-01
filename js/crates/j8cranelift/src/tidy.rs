//! Leaves out what was computed just before. [`crate::script::Script`] makes the code of each instruction for itself, and much of it asks for the same: the
//! address of the window, or an object's address from the value.
//!
//! What is asked for again far away is computed again, as registers are few.

use cranelift_codegen::ir::{Block, BlockArg, BlockCall, Function, Inst, InstructionData, Opcode, Type, Value, ValueDef};
use rustc_hash::FxHashMap as HashMap;

use crate::window::BlockOrder;

/// So many instructions later a value is computed again.
const NEAR: usize = 32;

/// An argument: a constant is the same as another one like it.
#[derive(Clone, Copy, PartialEq, Eq, Hash)]
enum Name {
    Value(Value),
    Bits(i64),
}

#[derive(Clone, PartialEq, Eq, Hash)]
struct Key(Opcode, Type, Option<i64>, [Option<Name>; 2]);

/// What was computed on the way here, and at the how manieth instruction it was used last.
type Made = HashMap<Key, (Value, usize)>;

fn name(func: &Function, v: Value) -> Name {
    let v = func.dfg.resolve_aliases(v);
    if let ValueDef::Result(inst, _) = func.dfg.value_def(v)
        && let InstructionData::UnaryImm { opcode: Opcode::Iconst, imm } = func.dfg.insts[inst]
    {
        return Name::Bits(imm.bits());
    }
    Name::Value(v)
}

fn key(func: &Function, inst: Inst) -> Option<Key> {
    let ty = || func.dfg.value_type(func.dfg.first_result(inst));
    let of = |v| Some(name(func, v));
    match func.dfg.insts[inst] {
        InstructionData::NullAry { opcode: opcode @ Opcode::GetPinnedReg } => Some(Key(opcode, ty(), None, [None; 2])),
        // Others are as short in the instruction itself.
        InstructionData::UnaryImm { opcode: opcode @ Opcode::Iconst, imm } if i32::try_from(imm.bits()).is_err() => Some(Key(opcode, ty(), Some(imm.bits()), [None; 2])),
        InstructionData::Binary { opcode: opcode @ (Opcode::Bxor | Opcode::Band | Opcode::Iadd | Opcode::Isub | Opcode::Ushr | Opcode::Ishl), args: [a, b] } => {
            Some(Key(opcode, ty(), None, [of(a), of(b)]))
        }
        // What only calls change.
        InstructionData::Load { opcode: opcode @ Opcode::Load, arg, flags, offset } if func.dfg.mem_flags[flags].readonly() => Some(Key(opcode, ty(), Some(i32::from(offset).into()), [of(arg), None])),
        _ => None,
    }
}

/// What the value is made from, if a constant was flipped in it: that and the constant.
fn flipped(func: &Function, v: Value) -> Option<(Value, i64)> {
    let ValueDef::Result(inst, _) = func.dfg.value_def(func.dfg.resolve_aliases(v)) else { return None };
    let InstructionData::Binary { opcode: Opcode::Bxor, args: [a, b] } = func.dfg.insts[inst] else { return None };
    let Name::Bits(bits) = name(func, b) else { return None };
    Some((func.dfg.resolve_aliases(a), bits))
}

pub fn tidy(func: &mut Function, flow: &BlockOrder) {
    let mut after: HashMap<Block, Made> = HashMap::default();
    // The window's address at the end of the blocks. It is asked for so often that it is worth a register.
    let mut windows: HashMap<Block, Option<Value>> = HashMap::default();
    let mut count = 0;
    for &block in &flow.blocks {
        let mut before = flow.cfg.pred_iter(block);
        let mut made = match (before.next(), before.next()) {
            // Registers are better used for what is on the common way.
            (Some(one), None) if func.layout.is_cold(block) == func.layout.is_cold(one.block) => after.get(&one.block).cloned().unwrap_or_default(),
            _ => Made::default(),
        };
        let mut all = flow.cfg.pred_iter(block).map(|from| windows.get(&from.block).copied().flatten());
        let first = all.next().flatten();
        let mut window = first.filter(|_| all.all(|other| other == first));
        let mut next = func.layout.first_inst(block);
        while let Some(inst) = next {
            next = func.layout.next_inst(inst);
            count += 1;
            let opcode = func.dfg.insts[inst].opcode();
            if opcode.is_call() || opcode == Opcode::SetPinnedReg {
                // Over a call all would have to be kept in memory.
                made.clear();
                window = None;
                continue;
            }
            if opcode == Opcode::GetPinnedReg {
                let result = func.dfg.first_result(inst);
                if let Some(v) = window {
                    func.dfg.clear_results(inst);
                    func.dfg.change_to_alias(result, v);
                    func.layout.remove_inst(inst);
                } else {
                    window = Some(result);
                }
                continue;
            }
            let Some(key) = key(func, inst) else { continue };
            let result = func.dfg.first_result(inst);
            let twice = (opcode == Opcode::Bxor).then(|| flipped(func, result)).flatten().and_then(|(v, bits)| flipped(func, v).filter(|&(_, b)| b == bits));
            let known = twice.map(|(v, _)| v).or_else(|| made.get(&key).filter(|(_, at)| count - at < NEAR).map(|&(v, _)| v));
            let v = known.unwrap_or(result);
            if known.is_some() {
                func.dfg.clear_results(inst);
                func.dfg.change_to_alias(result, v);
                func.layout.remove_inst(inst);
            }
            made.insert(key, (v, count));
        }
        after.insert(block, made);
        windows.insert(block, window);
    }
}

/// Leaves out loads that nobody uses, which Cranelift keeps, as others may ask for a trap, and what blocks get for nothing.
pub fn unload(func: &mut Function) {
    let dfg = &func.dfg;
    let goes = |inst: Inst| match dfg.insts[inst] {
        data @ InstructionData::Load { .. } => data.memflags_data(dfg).is_some_and(|flags| flags.notrap()),
        data => matches!(
            data.opcode(),
            Opcode::Bitcast | Opcode::Bxor | Opcode::Band | Opcode::Iadd | Opcode::Isub | Opcode::Ishl | Opcode::Ushr | Opcode::Uextend | Opcode::Iconst | Opcode::GetPinnedReg
        ),
    };
    // What each parameter is given, and what is of use to instructions that stay.
    let mut given: HashMap<Value, Vec<Value>> = HashMap::default();
    let mut used: Vec<Value> = Vec::new();
    for block in func.layout.blocks() {
        for inst in func.layout.block_insts(block) {
            if goes(inst) {
                continue;
            }
            // The values of a branch without those for the blocks.
            used.extend(dfg.inst_args(inst));
            for to in dfg.insts[inst].branch_destination(&dfg.jump_tables, &dfg.exception_tables) {
                for (arg, &param) in to.args(&dfg.value_lists).zip(dfg.block_params(to.block(&dfg.value_lists))) {
                    if let BlockArg::Value(v) = arg {
                        given.entry(param).or_default().push(v);
                    }
                }
            }
        }
    }
    // Value numbers are dense and this pass creates no new values.
    let mut live = vec![false; dfg.num_values()];
    while let Some(v) = used.pop() {
        let v = dfg.resolve_aliases(v);
        if core::mem::replace(&mut live[v.as_u32() as usize], true) {
            continue;
        }
        match dfg.value_def(v) {
            ValueDef::Result(inst, _) if goes(inst) => used.extend(dfg.inst_args(inst)),
            ValueDef::Param(..) => used.extend(given.remove(&v).into_iter().flatten()),
            _ => {}
        }
    }
    let is_live = |v: Value| live[v.as_u32() as usize];
    let dead: Vec<Inst> = func.layout.blocks().flat_map(|block| func.layout.block_insts(block)).filter(|&inst| goes(inst) && !is_live(dfg.first_result(inst))).collect();
    let entry = func.layout.entry_block();
    // Which parameters stay, of blocks where not all do.
    let short: HashMap<Block, Vec<bool>> = func
        .layout
        .blocks()
        .filter(|&block| Some(block) != entry)
        .filter(|&block| dfg.block_params(block).iter().any(|&v| !is_live(v)))
        .map(|block| (block, dfg.block_params(block).iter().copied().map(is_live).collect()))
        .collect();
    for inst in dead {
        func.layout.remove_inst(inst);
    }
    if short.is_empty() {
        return;
    }
    let branches: Vec<Inst> = func.layout.blocks().filter_map(|block| func.layout.last_inst(block)).collect();
    for inst in branches {
        let dfg = &mut func.dfg;
        let new: Vec<Option<BlockCall>> = dfg.insts[inst]
            .branch_destination(&dfg.jump_tables, &dfg.exception_tables)
            .iter()
            .map(|to| {
                let block = to.block(&dfg.value_lists);
                let stay = short.get(&block)?;
                Some((block, to.args(&dfg.value_lists).zip(stay).filter(|(_, stay)| **stay).map(|(arg, _)| arg).collect::<Vec<_>>()))
            })
            .collect::<Vec<_>>()
            .into_iter()
            .map(|new| new.map(|(block, args)| BlockCall::new(block, args, &mut dfg.value_lists)))
            .collect();
        for (to, new) in dfg.insts[inst].branch_destination_mut(&mut dfg.jump_tables, &mut dfg.exception_tables).iter_mut().zip(new) {
            if let Some(new) = new {
                *to = new;
            }
        }
    }
    for (block, stay) in short {
        let params = func.dfg.detach_block_params(block);
        let params: Vec<Value> = params.as_slice(&func.dfg.value_lists).to_vec();
        for (v, stay) in params.into_iter().zip(stay) {
            if stay {
                func.dfg.attach_block_param(block, v);
            }
        }
    }
}

/// Has who knows the way go there at once. The code of a comparison gives its answer to a block that branches by it, which other code does with the boolean;
/// mostly the answer is known where it is given.
pub fn shorten(func: &mut Function) {
    // The blocks that only branch by what they get, with the branch and its ways to go for yes and no. It may be in the block after it.
    let mut asks: HashMap<Block, (Inst, [BlockCall; 2])> = HashMap::default();
    for block in func.layout.blocks() {
        let Some(mut inst) = func.layout.first_inst(block) else { continue };
        if let InstructionData::Jump { destination, .. } = func.dfg.insts[inst]
            && destination.args(&func.dfg.value_lists).next().is_none()
            && let Some(first) = func.layout.first_inst(destination.block(&func.dfg.value_lists))
        {
            inst = first;
        }
        if let InstructionData::Brif { arg, blocks, .. } = func.dfg.insts[inst]
            && func.dfg.block_params(block) == [func.dfg.resolve_aliases(arg)]
        {
            asks.insert(block, (inst, blocks));
        }
    }
    if asks.is_empty() {
        return;
    }
    // Whoever goes past the block doesn't have what it gets, so nobody else may ask for that.
    let own: HashMap<Value, (Block, Inst)> = asks.iter().map(|(&block, &(branch, _))| (func.dfg.block_params(block)[0], (block, branch))).collect();
    for block in func.layout.blocks() {
        for inst in func.layout.block_insts(block) {
            for (i, v) in func.dfg.inst_values(inst).enumerate() {
                let Some(&(of, branch)) = own.get(&func.dfg.resolve_aliases(v)) else { continue };
                // The first value of the branch is what it goes by.
                if inst != branch || i > 0 {
                    asks.remove(&of);
                }
            }
        }
    }
    let blocks: Vec<Block> = func.layout.blocks().collect();
    for block in blocks {
        let Some(inst) = func.layout.last_inst(block) else { continue };
        match func.dfg.insts[inst] {
            InstructionData::Jump { destination, .. } => {
                let Some((v, ways)) = given(func, &asks, destination) else { continue };
                match name(func, v) {
                    Name::Bits(bits) => {
                        let way = again(func, ways[usize::from(bits == 0)]);
                        func.dfg.insts[inst] = InstructionData::Jump { opcode: Opcode::Jump, destination: way };
                    }
                    Name::Value(v) => {
                        let blocks = ways.map(|way| again(func, way));
                        func.dfg.insts[inst] = InstructionData::Brif { opcode: Opcode::Brif, arg: v, blocks };
                    }
                }
            }
            InstructionData::Brif { opcode, arg, blocks } => {
                let new = blocks.map(|to| match given(func, &asks, to).map(|(v, ways)| (name(func, v), ways)) {
                    Some((Name::Bits(bits), ways)) => again(func, ways[usize::from(bits == 0)]),
                    _ => to,
                });
                func.dfg.insts[inst] = InstructionData::Brif { opcode, arg, blocks: new };
            }
            _ => {}
        }
    }
}

/// What `to` gives to a block that only branches by it, and where that goes.
fn given(func: &Function, asks: &HashMap<Block, (Inst, [BlockCall; 2])>, to: BlockCall) -> Option<(Value, [BlockCall; 2])> {
    let pool = &func.dfg.value_lists;
    let (_, ways) = asks.get(&to.block(pool))?;
    let Some(BlockArg::Value(v)) = to.args(pool).next() else { return None };
    Some((v, *ways))
}

/// The same way for another branch.
fn again(func: &mut Function, way: BlockCall) -> BlockCall {
    let pool = &func.dfg.value_lists;
    let (block, args) = (way.block(pool), way.args(pool).collect::<Vec<_>>());
    BlockCall::new(block, args, &mut func.dfg.value_lists)
}
