//! Where the variables are that are looked for by name, as those of functions with a sloppy `eval` and of the code it runs.

use alloc::boxed::Box;
use core::cell::{OnceCell, RefCell};

use j8framework::{JsEnv, ShapeId, SmallStr};

use crate::Mutability;
use crate::lookups::spread;

/// The shapes of the contexts from one to that with a variable, or to the last if there is none with it. A shape never changes and its number
/// is not used again, so this holds for all contexts with these shapes.
pub struct Way {
    shapes: [u32; Self::DEPTH],
    depth: usize,
}

impl Way {
    const DEPTH: usize = 24;
    const NO_SHAPE: u32 = u32::MAX;

    pub const fn new() -> Self {
        Self { shapes: [0; Self::DEPTH], depth: 0 }
    }

    fn number(shape: Option<ShapeId>) -> u32 {
        shape.map_or(Self::NO_SHAPE, |s| s.0)
    }

    /// There is no variable in `env` that its shape does not tell. Longer ways are not kept.
    pub fn pass(&mut self, env: JsEnv<'_>) {
        if let Some(place) = self.shapes.get_mut(self.depth) {
            *place = Self::number(env.shape);
        }
        self.depth += 1;
    }

    /// Something was asked that shapes do not tell.
    pub fn lose(&mut self) {
        self.depth = Self::DEPTH + 1;
    }
}

struct Kept {
    name: SmallStr,
    way: Way,
    found: Option<(u32, Mutability)>,
}

type Places = [RefCell<Option<Box<Kept>>>; Scopes::SIZE];

/// A table with a place for each name in contexts of a shape, which the last one there has.
#[derive(Default)]
pub struct Scopes(OnceCell<Box<Places>>);

impl Scopes {
    const SIZE: usize = 1 << 10;

    fn at(env: JsEnv<'_>, name: &str) -> usize {
        let mut first = [0; 8];
        let n = name.len().min(first.len());
        first[..n].copy_from_slice(&name.as_bytes()[..n]);
        spread(Way::number(env.shape) as usize ^ (name.len() << 32), u64::from_le_bytes(first), Self::SIZE)
    }

    /// Whether what sloppy `eval`s declared in `env` has no `name`.
    pub fn is_undeclared(env: JsEnv<'_>, name: &str) -> bool {
        env.extension.is_none_or(|o| o.get().props().is_empty() || o.get().props().position(name).is_none())
    }

    /// The context with the variable `name` from `env` on and its slot, or none in the inner option if it is in none of the contexts.
    pub fn find<'scope>(&self, env: JsEnv<'scope>, name: &str) -> Option<Option<(JsEnv<'scope>, usize, Mutability)>> {
        let place = self.0.get()?[Self::at(env, name)].borrow();
        let kept = place.as_ref().filter(|kept| *kept.name == *name)?;
        let (last, before) = kept.way.shapes[..kept.way.depth].split_last()?;
        let same = |e: JsEnv<'scope>, shape: u32| Way::number(e.shape) == shape && Self::is_undeclared(e, name);
        let mut e = env;
        for &shape in before {
            if !same(e, shape) {
                return None;
            }
            e = e.parent?;
        }
        if !same(e, *last) {
            return None;
        }
        match kept.found {
            Some((slot, mutability)) => Some(Some((e, slot as usize, mutability))),
            None => e.parent.is_none().then_some(None),
        }
    }

    pub fn keep(&self, env: JsEnv<'_>, name: &str, way: Way, found: Option<(usize, Mutability)>) {
        if way.depth == 0 || way.depth > Way::DEPTH {
            return;
        }
        let Ok(found) = found.map(|(slot, mutability)| u32::try_from(slot).map(|slot| (slot, mutability))).transpose() else { return };
        let places = self.0.get_or_init(|| Box::new([const { RefCell::new(None) }; Self::SIZE]));
        *places[Self::at(env, name)].borrow_mut() = Some(Box::new(Kept { name: name.into(), way, found }));
    }
}
