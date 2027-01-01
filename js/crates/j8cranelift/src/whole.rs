//! Keeps whole numbers as integers from round to round of a loop.
//!
//! To a script all numbers are floats, and [`crate::script::Script`] computes with them as such. A loop's counter then is one that is added to, and made an
//! integer in each round to find an element by it, and what an operator on bits gives is made a float only to be made an integer again in the next round.
//! Here, what a block gets for a register that is known to have a [`Fact::Count`](crate::facts::Fact::Count) is an integer of 64 bits, and the float is made
//! from that where one is asked for. What asks for an integer, or compares two, then takes those.

use cranelift_codegen::cursor::{Cursor, FuncCursor};
use cranelift_codegen::ir::condcodes::{FloatCC, IntCC};
use cranelift_codegen::ir::types::{F64, I32, I64};
use cranelift_codegen::ir::{Block, BlockArg, BlockCall, Function, Inst, InstBuilder, InstructionData, MemFlagsData, Opcode, TrapCode, Type, Value, ValueDef};
use rustc_hash::{FxHashMap as HashMap, FxHashSet as HashSet};

use crate::facts::COUNT_BITS;
use crate::script::TO_INTEGER;
use crate::window::{BlockOrder, split};

/// How deep a sum is looked into.
const DEEP: usize = 4;

/// `counts` are parameters of blocks, floats that are whole numbers of at most [`COUNT_BITS`] and never -0.
pub fn whole(func: &mut Function, flow: &mut BlockOrder, mut counts: HashSet<Value>) {
    let mut whole = Wholes { func, counts: HashSet::default() };
    whole.same(&flow.blocks);
    whole.choose(&flow.blocks, &mut counts);
    if !counts.is_empty() && whole.change(&flow.blocks, &counts) {
        flow.refresh(whole.func);
    }
    whole.floats(&flow.blocks);
    whole.fold(&flow.blocks);
    whole.later(&flow.blocks);
}

struct Wholes<'f> {
    func: &'f mut Function,
    /// The parameters that are integers now.
    counts: HashSet<Value>,
}

impl Wholes<'_> {
    fn made(&self, v: Value) -> Option<InstructionData> {
        match self.func.dfg.value_def(self.func.dfg.resolve_aliases(v)) {
            ValueDef::Result(inst, 0) => Some(self.func.dfg.insts[inst]),
            _ => None,
        }
    }

    fn constant(&self, v: Value) -> Option<i64> {
        match self.made(v)? {
            InstructionData::UnaryImm { opcode: Opcode::Iconst, imm } => Some(imm.bits()),
            _ => None,
        }
    }

    /// The whole number that `v` always is.
    fn number(&self, v: Value) -> Option<i64> {
        let n = match self.made(v)? {
            InstructionData::UnaryIeee64 { opcode: Opcode::F64const, imm } => f64::from_bits(imm.bits()),
            InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. } => f64::from_bits(self.constant(arg)?.cast_unsigned()),
            _ => return None,
        };
        #[expect(clippy::cast_possible_truncation, reason = "checked")]
        (n.fract() == 0.0 && n.abs() <= f64::from(u32::MAX)).then_some(n as i64)
    }

    /// How many bits the float `v` has at most, without its sign, if it is a whole number, exact, and made from integers. Those in `more` count as such.
    fn bits(&self, v: Value, more: &HashSet<Value>, deep: usize) -> Option<u32> {
        let v = self.func.dfg.resolve_aliases(v);
        if more.contains(&v) {
            return Some(COUNT_BITS);
        }
        if let Some(n) = self.number(v) {
            return Some(u64::BITS - n.unsigned_abs().leading_zeros());
        }
        let of = |v| self.bits(v, more, deep.checked_sub(1)?);
        let bits = match self.made(v)? {
            InstructionData::Unary { opcode: Opcode::FcvtFromSint | Opcode::FcvtFromUint, arg } if self.func.dfg.value_type(arg) == I32 => 32,
            InstructionData::Unary { opcode: Opcode::FcvtFromSint, arg } if self.counts.contains(&self.func.dfg.resolve_aliases(arg)) => COUNT_BITS,
            InstructionData::Binary { opcode: Opcode::Fadd | Opcode::Fsub, args: [a, b] } => of(a)?.max(of(b)?) + 1,
            InstructionData::Binary { opcode: Opcode::Fmul, args: [a, b] } => of(a)? + of(b)?,
            _ => return None,
        };
        (bits <= f64::MANTISSA_DIGITS).then_some(bits)
    }

    fn is(&self, v: Value) -> bool {
        self.bits(v, &HashSet::default(), DEEP).is_some()
    }

    /// The low bits, as many as `ty` has, of a number that [`Self::is`] one, before `inst`.
    fn integer(&mut self, inst: Inst, v: Value, ty: Type) -> Value {
        let v = self.func.dfg.resolve_aliases(v);
        let (number, made) = (self.number(v), self.made(v));
        if let (None, Some(InstructionData::Binary { opcode, args })) = (number, made) {
            let [a, b] = args.map(|v| self.integer(inst, v, ty));
            let mut at = self.at(inst);
            return match opcode {
                Opcode::Fadd => at.ins().iadd(a, b),
                Opcode::Fsub => at.ins().isub(a, b),
                _ => at.ins().imul(a, b),
            };
        }
        if let Some(n) = number {
            #[expect(clippy::cast_possible_truncation, reason = "the low bits are asked for")]
            let n = if ty == I32 { i64::from(n as i32) } else { n };
            return self.at(inst).ins().iconst(ty, n);
        }
        let Some(InstructionData::Unary { opcode, arg }) = made else { unreachable!("it was seen to be whole") };
        let has = self.func.dfg.value_type(arg);
        let mut at = self.at(inst);
        match opcode {
            _ if has == ty => arg,
            _ if has == I64 => at.ins().ireduce(I32, arg),
            Opcode::FcvtFromUint => at.ins().uextend(I64, arg),
            _ => at.ins().sextend(I64, arg),
        }
    }

    fn at(&mut self, inst: Inst) -> FuncCursor<'_> {
        let mut at = FuncCursor::new(self.func).at_inst(inst);
        at.use_srcloc(inst);
        at
    }

    /// Takes a number itself where it was made a word only to be made a number again, as around a merged function: else it would not be seen to be the same.
    fn same(&mut self, blocks: &[Block]) {
        for &block in blocks {
            let mut next = self.func.layout.first_inst(block);
            while let Some(inst) = next {
                next = self.func.layout.next_inst(inst);
                let InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. } = self.func.dfg.insts[inst] else { continue };
                let Some(InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg: v, .. }) = self.made(arg) else { continue };
                let old = self.func.dfg.first_result(inst);
                if self.func.dfg.value_type(v) == self.func.dfg.value_type(old) {
                    self.func.dfg.clear_results(inst);
                    self.func.dfg.change_to_alias(old, v);
                    self.func.layout.remove_inst(inst);
                }
            }
        }
    }

    /// Takes away those `counts` that get no integer from anywhere: they would only be changed back and forth.
    fn choose(&self, blocks: &[Block], counts: &mut HashSet<Value>) {
        while !counts.is_empty() {
            // What is only given constants is as good, but not if something else comes from anywhere on the common way.
            let (mut good, mut constant, mut other): (HashSet<Value>, HashSet<Value>, HashSet<Value>) = Default::default();
            self.ways(blocks, |from, param, v| {
                if !counts.contains(&param) || self.func.dfg.resolve_aliases(v) == param || self.func.layout.is_cold(from) {
                    return;
                }
                let into = match self.number(v) {
                    Some(_) => &mut constant,
                    None if self.bits(v, counts, DEEP).is_some() => &mut good,
                    None => &mut other,
                };
                into.insert(param);
            });
            good.extend(constant.difference(&other));
            if good.len() == counts.len() {
                return;
            }
            *counts = good;
        }
    }

    /// Each parameter with what it is given, by the block that gives it.
    fn ways(&self, blocks: &[Block], mut each: impl FnMut(Block, Value, Value)) {
        let dfg = &self.func.dfg;
        for &block in blocks {
            let Some(last) = self.func.layout.last_inst(block) else { continue };
            for to in dfg.insts[last].branch_destination(&dfg.jump_tables, &dfg.exception_tables) {
                for (arg, &param) in to.args(&dfg.value_lists).zip(dfg.block_params(to.block(&dfg.value_lists))) {
                    if let BlockArg::Value(v) = arg {
                        each(block, param, v);
                    }
                }
            }
        }
    }

    /// Makes `counts` integers.
    fn change(&mut self, blocks: &[Block], counts: &HashSet<Value>) -> bool {
        let mut edges_changed = false;
        let mut which: HashMap<Block, Vec<usize>> = HashMap::default();
        for &block in blocks {
            for (i, v) in self.func.dfg.block_params(block).to_vec().into_iter().enumerate() {
                if counts.contains(&v) {
                    let int = self.func.dfg.replace_block_param(v, I64);
                    let mut at = FuncCursor::new(self.func).at_first_insertion_point(block);
                    let float = at.ins().fcvt_from_sint(F64, int);
                    self.func.dfg.change_to_alias(v, float);
                    self.counts.insert(int);
                    which.entry(block).or_default().push(i);
                }
            }
        }
        for &block in blocks {
            let Some(last) = self.func.layout.last_inst(block) else { continue };
            let dfg = &self.func.dfg;
            let calls: Vec<Block> = dfg.insts[last].branch_destination(&dfg.jump_tables, &dfg.exception_tables).iter().map(|call| call.block(&dfg.value_lists)).collect();
            let single = calls.len() == 1;
            for (n, to) in calls.into_iter().enumerate() {
                let Some(which) = which.get(&to) else { continue };
                let (before, n) = if single {
                    (last, n)
                } else {
                    edges_changed = true;
                    (split(self.func, block, last, n, to), 0)
                };
                let dfg = &self.func.dfg;
                let call = dfg.insts[before].branch_destination(&dfg.jump_tables, &dfg.exception_tables)[n];
                let mut args: Vec<BlockArg> = call.args(&dfg.value_lists).collect();
                for &i in which {
                    let BlockArg::Value(v) = args[i] else { continue };
                    args[i] = BlockArg::Value(if self.is(v) { self.integer(before, v, I64) } else { self.shifted(before, v) });
                }
                let dfg = &mut self.func.dfg;
                let call = &mut dfg.insts[before].branch_destination_mut(&mut dfg.jump_tables, &mut dfg.exception_tables)[n];
                call.clear(&mut dfg.value_lists);
                call.extend(args, &mut dfg.value_lists);
            }
        }
        edges_changed
    }

    /// Loads as numbers what is only taken as such on the common way, or stored elsewhere.
    fn load(&mut self, blocks: &[Block], taken: &HashSet<Value>, words: &HashSet<Value>) {
        for &block in blocks {
            let mut next = self.func.layout.first_inst(block);
            while let Some(inst) = next {
                next = self.func.layout.next_inst(inst);
                let InstructionData::Load { opcode: Opcode::Load, arg, flags, offset } = self.func.dfg.insts[inst] else { continue };
                let word = self.func.dfg.first_result(inst);
                if self.func.dfg.value_type(word) != I64 || !taken.contains(&word) || words.contains(&word) {
                    continue;
                }
                let flags = self.func.dfg.mem_flags[flags];
                let mut at = self.at(inst);
                let number = at.ins().load(F64, flags, arg, offset);
                let new = at.ins().bitcast(I64, MemFlagsData::new(), number);
                self.func.dfg.clear_results(inst);
                self.func.dfg.change_to_alias(word, new);
                self.func.layout.remove_inst(inst);
            }
        }
    }

    /// Gives as numbers what blocks get as words, where the words are made from numbers and taken as such: what a merged function returns, for one.
    fn floats(&mut self, blocks: &[Block]) {
        let is_word = |whole: &Self, v: Value| match whole.made(v) {
            Some(InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. }) => whole.func.dfg.value_type(arg) == F64,
            _ => false,
        };
        let (mut good, mut bad): (HashSet<Value>, HashSet<Value>) = Default::default();
        self.ways(blocks, |from, param, v| {
            if self.func.dfg.value_type(param) != I64 || self.counts.contains(&param) {
                return;
            }
            if is_word(self, v) {
                good.insert(param);
            } else if !self.func.layout.is_cold(from) && self.constant(v).is_none() {
                bad.insert(param);
            }
        });
        let (mut taken, mut words): (HashSet<Value>, HashSet<Value>) = Default::default();
        for &block in blocks {
            let cold = self.func.layout.is_cold(block);
            for inst in self.func.layout.block_insts(block) {
                let dfg = &self.func.dfg;
                match dfg.insts[inst] {
                    InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. } => _ = taken.insert(dfg.resolve_aliases(arg)),
                    InstructionData::Store { opcode: Opcode::Store, args: [_, to], .. } => _ = words.insert(dfg.resolve_aliases(to)),
                    _ if cold => {}
                    _ => words.extend(dfg.inst_values(inst).map(|v| dfg.resolve_aliases(v))),
                }
            }
        }
        self.load(blocks, &taken, &words);
        good.retain(|v| !bad.contains(v) && taken.contains(v));
        if good.is_empty() {
            return;
        }
        let mut which: HashMap<Block, Vec<usize>> = HashMap::default();
        for &block in blocks {
            for (i, v) in self.func.dfg.block_params(block).to_vec().into_iter().enumerate() {
                if good.contains(&v) {
                    let number = self.func.dfg.replace_block_param(v, F64);
                    let mut at = FuncCursor::new(self.func).at_first_insertion_point(block);
                    let word = at.ins().bitcast(I64, MemFlagsData::new(), number);
                    self.func.dfg.change_to_alias(v, word);
                    which.entry(block).or_default().push(i);
                }
            }
        }
        for &block in blocks {
            let Some(last) = self.func.layout.last_inst(block) else { continue };
            let dfg = &self.func.dfg;
            let calls: Vec<BlockCall> = dfg.insts[last].branch_destination(&dfg.jump_tables, &dfg.exception_tables).to_vec();
            for (n, call) in calls.into_iter().enumerate() {
                let lists = &self.func.dfg.value_lists;
                let Some(which) = which.get(&call.block(lists)) else { continue };
                let mut args: Vec<BlockArg> = call.args(lists).collect();
                for &i in which {
                    if let BlockArg::Value(v) = args[i] {
                        args[i] = BlockArg::Value(self.at(last).ins().bitcast(F64, MemFlagsData::new(), v));
                    }
                }
                let dfg = &mut self.func.dfg;
                let call = &mut dfg.insts[last].branch_destination_mut(&mut dfg.jump_tables, &mut dfg.exception_tables)[n];
                call.clear(&mut dfg.value_lists);
                call.extend(args, &mut dfg.value_lists);
            }
        }
    }

    /// A whole number of at most [`COUNT_BITS`] as an integer, however it was made.
    fn shifted(&mut self, inst: Inst, v: Value) -> Value {
        const { assert!(COUNT_BITS < 51) };
        let mut at = self.at(inst);
        let shift = at.ins().f64const(TO_INTEGER);
        let moved = at.ins().fadd(v, shift);
        let word = at.ins().bitcast(I64, MemFlagsData::new(), moved);
        if cfg!(debug_assertions) {
            // It is what it is said to be.
            let back = at.ins().fsub(moved, shift);
            let [back, v] = [back, v].map(|v| at.ins().bitcast(I64, MemFlagsData::new(), v));
            let same = at.ins().icmp(IntCC::Equal, back, v);
            at.ins().trapz(same, TrapCode::unwrap_user(1));
        }
        at.ins().iadd_imm_s(word, TO_INTEGER.to_bits().cast_signed().wrapping_neg())
    }

    /// The number that was moved to have its integer in the low bits of `word`.
    fn moved(&self, word: Value) -> Option<Value> {
        let InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. } = self.made(word)? else { return None };
        let InstructionData::Binary { opcode: Opcode::Fadd, args: [v, by] } = self.made(arg)? else { return None };
        let InstructionData::UnaryIeee64 { opcode: Opcode::F64const, imm } = self.made(by)? else { return None };
        // Of a larger one other bits would come.
        (imm.bits() == TO_INTEGER.to_bits() && self.bits(v, &HashSet::default(), DEEP).is_some_and(|bits| bits < 51)).then_some(v)
    }

    /// Takes the integers themselves where they were made from floats.
    fn fold(&mut self, blocks: &[Block]) {
        const BACK: i64 = TO_INTEGER.to_bits().cast_signed().wrapping_neg();
        for &block in blocks {
            let mut next = self.func.layout.first_inst(block);
            while let Some(inst) = next {
                next = self.func.layout.next_inst(inst);
                let new = match self.func.dfg.insts[inst] {
                    InstructionData::Store { opcode: Opcode::Store, args: [v, _], .. } => {
                        // The same word, from where it is.
                        if let Some(InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg: number, .. }) = self.made(v)
                            && self.func.dfg.value_type(number) == F64
                        {
                            self.func.dfg.inst_args_mut(inst)[0] = number;
                        }
                        continue;
                    }
                    InstructionData::Unary { opcode: Opcode::Ireduce, arg } if self.func.dfg.value_type(self.func.dfg.first_result(inst)) == I32 => {
                        let Some(v) = self.moved(arg) else { continue };
                        self.integer(inst, v, I32)
                    }
                    InstructionData::Binary { opcode: Opcode::Iadd, args: [a, b] } if self.constant(b) == Some(BACK) => {
                        let Some(v) = self.moved(a) else { continue };
                        self.integer(inst, v, I64)
                    }
                    InstructionData::FloatCompare { opcode: Opcode::Fcmp, cond, args: [a, b] } if self.func.dfg.value_type(a) == F64 && self.is(a) && self.is(b) => {
                        let Some(cond) = as_integers(cond) else { continue };
                        let [a, b] = [a, b].map(|v| self.integer(inst, v, I64));
                        self.at(inst).ins().icmp(cond, a, b)
                    }
                    // The number that the word was made from.
                    InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg, .. } => match self.made(arg) {
                        Some(InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, arg: v, .. }) if self.func.dfg.value_type(v) == self.func.dfg.value_type(self.func.dfg.first_result(inst)) => v,
                        _ => continue,
                    },
                    _ => continue,
                };
                let old = self.func.dfg.first_result(inst);
                self.func.dfg.clear_results(inst);
                self.func.dfg.change_to_alias(old, new);
                self.func.layout.remove_inst(inst);
            }
        }
    }

    /// Makes the floats that only ways that are hardly ever taken ask for on these, and leaves out what nobody asks for any more.
    fn later(&mut self, blocks: &[Block]) {
        // How often each is asked for on the common way, by its number, and who asks for it elsewhere, of those that may be made there.
        let mut common = vec![0u32; self.func.dfg.num_values()];
        let mut others: HashMap<Value, Vec<Inst>> = HashMap::default();
        let number = |v: Value| v.as_u32() as usize;
        for block in self.func.layout.blocks() {
            let cold = self.func.layout.is_cold(block);
            for inst in self.func.layout.block_insts(block) {
                for v in self.func.dfg.inst_values(inst) {
                    let v = self.func.dfg.resolve_aliases(v);
                    if !cold {
                        common[number(v)] += 1;
                    } else if let ValueDef::Result(made, _) = self.func.dfg.value_def(v)
                        && self.may_move(made)
                    {
                        others.entry(v).or_default().push(inst);
                    }
                }
            }
        }
        for &block in blocks.iter().rev() {
            if self.func.layout.is_cold(block) {
                continue;
            }
            let mut next = self.func.layout.last_inst(block);
            while let Some(inst) = next {
                next = self.func.layout.prev_inst(inst);
                if !self.may_move(inst) {
                    continue;
                }
                let result = self.func.dfg.first_result(inst);
                if common[number(result)] > 0 {
                    continue;
                }
                let Some(moves) = self.pure(inst) else { continue };
                let users = others.remove(&result).unwrap_or_default();
                if !moves && !users.is_empty() {
                    continue;
                }
                let of: Vec<Value> = self.func.dfg.inst_args(inst).iter().map(|&v| self.func.dfg.resolve_aliases(v)).collect();
                for copy in self.copy(inst, users) {
                    of.iter().for_each(|&v| others.entry(v).or_default().push(copy));
                }
                for v in of {
                    common[number(v)] -= 1;
                }
                self.func.layout.remove_inst(inst);
            }
        }
    }

    /// Whether [`Self::pure`] may give something for `inst`.
    fn may_move(&self, inst: Inst) -> bool {
        matches!(
            self.func.dfg.insts[inst].opcode(),
            Opcode::FcvtFromSint | Opcode::FcvtFromUint | Opcode::F64const | Opcode::Bitcast | Opcode::Fadd | Opcode::Fsub | Opcode::Fmul | Opcode::Iconst | Opcode::Ireduce | Opcode::Sextend | Opcode::Uextend | Opcode::Iadd | Opcode::Isub | Opcode::Imul | Opcode::Fcmp
        )
    }

    /// Whether `inst`, which does nothing but to make a value, may be done elsewhere too.
    fn pure(&self, inst: Inst) -> Option<bool> {
        match self.func.dfg.insts[inst] {
            InstructionData::Unary { opcode: Opcode::FcvtFromSint | Opcode::FcvtFromUint, .. }
            | InstructionData::UnaryIeee64 { .. }
            | InstructionData::LoadNoOffset { opcode: Opcode::Bitcast, .. } => Some(true),
            InstructionData::Binary { opcode: Opcode::Fadd | Opcode::Fsub | Opcode::Fmul, .. } => Some(self.is(self.func.dfg.first_result(inst))),
            InstructionData::UnaryImm { opcode: Opcode::Iconst, .. }
            | InstructionData::Unary { opcode: Opcode::Ireduce | Opcode::Sextend | Opcode::Uextend, .. }
            | InstructionData::Binary { opcode: Opcode::Iadd | Opcode::Isub | Opcode::Imul, .. }
            | InstructionData::FloatCompare { opcode: Opcode::Fcmp, .. } => Some(false),
            _ => None,
        }
    }

    /// Does `inst` again in each block of `users`, before the first of them there, and has them take what comes of that. Gives the new ones.
    fn copy(&mut self, inst: Inst, users: Vec<Inst>) -> Vec<Inst> {
        let result = self.func.dfg.first_result(inst);
        let mut there: Vec<(Block, Vec<Inst>)> = Vec::new();
        for user in users {
            let Some(block) = self.func.layout.inst_block(user) else { continue };
            match there.iter_mut().find(|(b, _)| *b == block) {
                Some((_, all)) => all.push(user),
                None => there.push((block, vec![user])),
            }
        }
        let mut copies = Vec::new();
        for (_, users) in there {
            let Some(&first) = users.iter().min_by(|&&a, &&b| self.func.layout.pp_cmp(a, b)) else { continue };
            let copy = self.func.dfg.clone_inst(inst);
            self.func.layout.insert_inst(copy, first);
            self.func.set_srcloc(copy, self.func.srcloc(first));
            copies.push(copy);
            let new = self.func.dfg.first_result(copy);
            for user in users {
                let dfg = &mut self.func.dfg;
                let old: Vec<bool> = dfg.inst_values(user).map(|v| dfg.resolve_aliases(v) == result).collect();
                let mut old = old.into_iter();
                dfg.map_inst_values(user, |v| if old.next() == Some(true) { new } else { v });
            }
        }
        copies
    }
}

/// The same comparison of integers.
fn as_integers(cond: FloatCC) -> Option<IntCC> {
    Some(match cond {
        FloatCC::Equal | FloatCC::UnorderedOrEqual => IntCC::Equal,
        FloatCC::NotEqual | FloatCC::OrderedNotEqual => IntCC::NotEqual,
        FloatCC::LessThan | FloatCC::UnorderedOrLessThan => IntCC::SignedLessThan,
        FloatCC::LessThanOrEqual | FloatCC::UnorderedOrLessThanOrEqual => IntCC::SignedLessThanOrEqual,
        FloatCC::GreaterThan | FloatCC::UnorderedOrGreaterThan => IntCC::SignedGreaterThan,
        FloatCC::GreaterThanOrEqual | FloatCC::UnorderedOrGreaterThanOrEqual => IntCC::SignedGreaterThanOrEqual,
        FloatCC::Ordered | FloatCC::Unordered => return None,
    })
}
