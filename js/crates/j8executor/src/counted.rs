//! Small counted loops with an integer accumulator, before machine code is ready.
//! The body must be straight-line arithmetic with no loads from the heap.

use core::num::Wrapping;
use j8bytecode::{Insn, Op};
use j8framework::Value;
use crate::{Budget, ExecutionData, Executor, interp::{HandlerIndex, Window}};

const MAX_OPS: usize = 12;

// A register's low bits as a function of the incoming accumulator, index and a constant.
#[derive(Clone, Copy)]
struct Linear([Wrapping<i32>; 3]);

impl Linear {
    fn constant(n: i32) -> Self {
        Self([Wrapping(0), Wrapping(0), Wrapping(n)])
    }

    fn add(self, rhs: Self) -> Self {
        Self(core::array::from_fn(|k| self.0[k] + rhs.0[k]))
    }

    fn scale(self, n: i32) -> Self {
        Self(self.0.map(|a| a * Wrapping(n)))
    }
}

/// Only the index and accumulator can be live inputs. Other registers have
/// to have been written within this iteration before they are read.
fn analyze(body: &[Insn], branch: Insn) -> Option<(u16, Linear)> {
    let last = *body.last()?;
    let acc = last.d();
    // The recurrence must yield a signed 32-bit value on every iteration.
    match last.op()? {
        Op::ShlImm => {}
        Op::OrImm | Op::XorImm if last.imm16() == 0 => {}
        Op::AndImm if last.imm16() == -1 => {}
        _ => return None,
    }
    let mut regs = [(0u16, Linear::constant(0)); MAX_OPS + 2];
    regs[0] = (acc, Linear([Wrapping(1), Wrapping(0), Wrapping(0)]));
    regs[1] = (branch.a(), Linear([Wrapping(0), Wrapping(1), Wrapping(0)]));
    for (i, w) in body.iter().enumerate() {
        if w.d() == branch.a() || w.d() == branch.b() {
            return None;
        }
        // Starting at 32 bits, each addition can grow by at most one bit.
        // Shifts truncate again. Even 12 additions are exact in a JS Number.
        // A signed zero is immaterial to the final bitwise conversion.
        let get = |r| regs[..i + 2].iter().rev().find(|(k, _)| *k == r).map(|p| p.1);
        let v = match w.op()? {
            Op::LoadInt => Linear::constant(w.imm32().cast_signed()),
            Op::Mov => get(w.a())?,
            Op::Add => get(w.a())?.add(get(w.b())?),
            Op::AddImm => get(w.a())?.add(Linear::constant(w.imm16().into())),
            Op::Sub => get(w.a())?.add(get(w.b())?.scale(-1)),
            Op::Neg => get(w.a())?.scale(-1),
            Op::ShlImm => get(w.a())?.scale(1i32.wrapping_shl(u32::from(w.b()))),
            Op::OrImm | Op::XorImm if w.imm16() == 0 => get(w.a())?,
            Op::AndImm if w.imm16() == -1 => get(w.a())?,
            _ => return None,
        };
        regs[i + 2] = (w.d(), v);
    }
    Some((acc, regs[body.len() + 1].1))
}

#[expect(clippy::cast_possible_truncation, reason = "only accept exact signed integers")]
fn integer(value: Value<'_>) -> Option<i32> {
    let n = value.as_number()?;
    let i = n as i32;
    (f64::from(i) == n).then_some(i)
}

impl Executor<'_> {
    /// After an ordinary taken LoopInc. Leave the last iteration to the normal
    /// handlers so all temporary registers are restored before any exit, tier
    /// transition or budget check. There are no intervening calls or branches.
    #[inline(never)]
    pub(crate) fn batch_counted(&self, prepared: &ExecutionData, at: usize, window: &Window<'_>, budget: &mut Budget<'_>) -> Option<()> {
        let branch = prepared.code.insns[at];
        let len = usize::from(branch.off().unsigned_abs());
        if branch.off() >= 0 || len > MAX_OPS {
            return None;
        }
        let start = at.checked_sub(len)?;
        let i = integer(window.get(branch.a()))?;
        let limit = integer(window.get(branch.b()))?;
        if i >= limit {
            return None;
        }
        let per_turn = isize::try_from(len + 1).ok()?;
        let ticks = (budget.tick - 1) / per_turn;
        let count = &prepared.heat.count;
        let left = self.machine_threshold.0.saturating_sub(count.get()).saturating_sub(1);
        // Stay strictly before both the next compilation decision and the
        // next budget check. Tiny batches cost more to analyze than to run.
        let n = left.min(u32::try_from(ticks).unwrap_or(u32::MAX)).min(limit.abs_diff(i) - 1);
        if n < 16 {
            return None;
        }
        let body = &prepared.code.insns[start..at];
        // No debugger, first-run tracking, machine entries or feedback handlers.
        if prepared.handlers.get().is_some_and(|handlers| body.iter().enumerate().any(|(k, &w)| handlers[start + k].get() != HandlerIndex::of(w, false))) {
            return None;
        }
        let (acc, Linear([a, b, c])) = analyze(body, branch)?;
        let mut x = Wrapping(integer(window.get(acc))?);
        let end = i.checked_add_unsigned(n)?;
        let charge = isize::try_from(n).ok()? * per_turn;
        for j in i..end {
            x = a * x + b * Wrapping(j) + c;
        }
        window.set(acc, Value::Number(x.0.into()));
        window.set(branch.a(), Value::Number(end.into()));
        count.set(count.get() + n);
        let batched = &prepared.heat.batched;
        batched.set(batched.get().saturating_add(u16::try_from(n).unwrap_or(u16::MAX)));
        let turns = prepared.loop_counter(at);
        turns.set(turns.get().saturating_add(n));
        budget.tick -= charge;
        Some(())
    }
}
