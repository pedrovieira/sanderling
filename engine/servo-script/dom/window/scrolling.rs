/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

//! Added for Sanderling: scrolling that takes time, which Servo does not have. Scripts and
//! stylesheets can ask for it (`scroll-behavior`), and boxes with `scroll-snap-type` come to rest at
//! one of their snap positions. The script thread moves the box a little in each frame.

use std::time::{Duration, Instant};

use app_units::Au;
use js::context::JSContext;
use layout_api::ScrollContainerQueryFlags;
use script_bindings::codegen::GenericBindings::WindowBinding::ScrollBehavior;
use script_bindings::inheritance::Castable;
use script_bindings::root::{Dom, DomRoot};
use style::computed_values::scroll_behavior::T as ComputedScrollBehavior;
use style::values::computed::{
    NonNegativeLengthPercentageOrAuto, ScrollSnapAxis, ScrollSnapStop, ScrollSnapStrictness,
};
use style::logical_geometry::WritingMode;
use style::values::specified::box_::ScrollSnapAlignKeyword;
use webrender_api::units::LayoutVector2D;

use super::scrolling_box::{ScrollingBox, ScrollingBoxSource};
use crate::dom::bindings::codegen::Bindings::DocumentBinding::DocumentMethods;
use crate::dom::document::Document;
use crate::dom::element::Element;
use crate::dom::eventtarget::EventTarget;
use crate::dom::iterators::ShadowIncluding;
use crate::dom::node::{Node, NodeTraits};
use crate::dom::userscripts::is_agent_waiting;

/// How long a smooth scroll takes at least and at most.
const SHORTEST: Duration = Duration::from_millis(150);
const LONGEST: Duration = Duration::from_millis(450);

/// The user has stopped scrolling when nothing has moved for this long.
const REST: Duration = Duration::from_millis(100);

/// What moves less than this many pixels has not moved.
const NOTHING: f32 = 0.5;

/// From how many pixels on the user means to leave the snap position where the box was.
const MEANT: f32 = 20.;

/// A box that has not come to rest.
#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
pub(crate) struct OngoingScroll {
    /// The element that scrolls, or the document for the viewport.
    target: Dom<EventTarget>,
    #[no_trace]
    #[ignore_malloc_size_of = "small"]
    kind: Kind,
}

#[derive(Clone, Copy)]
enum Kind {
    Smooth {
        from: LayoutVector2D,
        to: LayoutVector2D,
        started: Instant,
        takes: Duration,
    },
    /// The user scrolls.
    ByHand {
        from: LayoutVector2D,
        moved: Instant,
    },
}

/// What asked for a scroll, which decides about the snap position.
#[derive(Clone, Copy, PartialEq)]
pub(crate) enum ScrollIntention {
    /// To be at the position, or as near as possible.
    Position,
    /// To go some way from where the box is.
    Direction,
}

/// A box that rests at a snap position, and what it is aligned with. When the layout changes, it
/// follows. <https://drafts.csswg.org/css-scroll-snap-1/#re-snap>
#[derive(JSTraceable, MallocSizeOf)]
#[cfg_attr(crown, crown::unrooted_must_root_lint::must_root)]
pub(crate) struct SnappedBox {
    target: Dom<EventTarget>,
    /// Horizontally and vertically.
    aligned_with: (Option<Dom<Element>>, Option<Dom<Element>>),
    #[no_trace]
    position: LayoutVector2D,
}

fn eased(share: f32) -> f32 {
    share * share * (3. - 2. * share)
}

fn vector_of(target: &EventTarget, cx: &mut JSContext) -> LayoutVector2D {
    match target.downcast::<Element>() {
        Some(element) => element.owner_window().scroll_offset_query(cx, element.upcast()),
        None => target
            .downcast::<Document>()
            .map(|document| document.window().scroll_offset(cx))
            .unwrap_or_default(),
    }
}

impl Document {
    /// Whether a scroll of this box goes on, so that it has not ended yet.
    pub(crate) fn is_scrolling(&self, target: &EventTarget) -> bool {
        self.ongoing_scrolls()
            .borrow()
            .iter()
            .any(|scroll| &*scroll.target == target)
    }

    pub(crate) fn is_scrolling_smoothly(&self, target: &EventTarget) -> bool {
        self.ongoing_scrolls().borrow().iter().any(|scroll| {
            &*scroll.target == target && matches!(scroll.kind, Kind::Smooth { .. })
        })
    }

    fn kind_of_scroll(&self, target: &EventTarget) -> Option<Kind> {
        let scrolls = self.ongoing_scrolls().borrow();
        let scroll = scrolls.iter().find(|scroll| &*scroll.target == target)?;
        Some(scroll.kind)
    }

    /// How far a smooth scroll of this box still has to go.
    pub(crate) fn rest_of_scroll(
        &self,
        cx: &mut JSContext,
        target: &EventTarget,
    ) -> LayoutVector2D {
        match self.kind_of_scroll(target) {
            Some(Kind::Smooth { to, .. }) => to - vector_of(target, cx),
            _ => LayoutVector2D::zero(),
        }
    }

    pub(crate) fn forget_scroll(&self, target: &EventTarget) {
        self.ongoing_scrolls()
            .borrow_mut()
            .retain(|scroll| &*scroll.target != target);
    }

    fn set_scroll(&self, target: &EventTarget, kind: Kind) {
        self.forget_scroll(target);
        self.ongoing_scrolls().borrow_mut().push(OngoingScroll {
            target: Dom::from_ref(target),
            kind,
        });
    }

    /// Starts a smooth scroll, if this is one, which the next frames go on with. `associated` is the
    /// element whose style counts. Returns whether it did.
    pub(crate) fn start_smooth_scroll(
        &self,
        cx: &mut JSContext,
        target: &EventTarget,
        associated: Option<&Element>,
        to: LayoutVector2D,
        behavior: ScrollBehavior,
    ) -> bool {
        // A page can ask for the same scroll again and again while it goes on.
        if let Some(Kind::Smooth { to: before, .. }) = self.kind_of_scroll(target) &&
            behavior != ScrollBehavior::Instant &&
            (before - to).length() < 1.
        {
            return true;
        }
        self.forget_scroll(target);
        let is_smooth = match behavior {
            ScrollBehavior::Smooth => true,
            ScrollBehavior::Instant => false,
            ScrollBehavior::Auto => associated
                .and_then(|element| element.style(cx))
                .is_some_and(|style| {
                    style.get_box().scroll_behavior == ComputedScrollBehavior::Smooth
                }),
        };
        // Nobody sees the frames in between, or an agent waits for the last one.
        if !is_smooth || self.window().throttled() || is_agent_waiting() {
            return false;
        }
        let from = vector_of(target, cx);
        let distance = (to - from).length();
        if distance < 1. {
            return false;
        }
        self.set_scroll(
            target,
            Kind::Smooth {
                from,
                to,
                started: Instant::now(),
                takes: (SHORTEST + Duration::from_secs_f32(distance / 4000.)).min(LONGEST),
            },
        );
        true
    }

    /// The user has moved this box, which was at `from` until now.
    pub(crate) fn note_scroll_by_hand(&self, target: &EventTarget, from: LayoutVector2D) {
        let first = self
            .ongoing_scrolls()
            .borrow()
            .iter()
            .find(|scroll| &*scroll.target == target)
            .and_then(|scroll| match scroll.kind {
                Kind::ByHand { from, .. } => Some(from),
                Kind::Smooth { .. } => None,
            });
        self.set_scroll(
            target,
            Kind::ByHand {
                from: first.unwrap_or(from),
                moved: Instant::now(),
            },
        );
    }

    /// When the next step of the ongoing scrolls is due.
    pub(crate) fn time_until_next_scroll_step(&self) -> Option<Duration> {
        self.ongoing_scrolls()
            .borrow()
            .iter()
            .map(|scroll| match scroll.kind {
                Kind::Smooth { .. } => Duration::ZERO,
                Kind::ByHand { moved, .. } => REST.saturating_sub(moved.elapsed()),
            })
            .min()
    }

    /// Moves what scrolls smoothly, and ends what has come to rest.
    pub(crate) fn go_on_with_scrolls(&self, cx: &mut JSContext) {
        if self.ongoing_scrolls().borrow().is_empty() {
            return;
        }
        let scrolls: Vec<_> = self
            .ongoing_scrolls()
            .borrow()
            .iter()
            .map(|scroll| (scroll.target.as_rooted(), scroll.kind))
            .collect();
        for (target, kind) in scrolls {
            match kind {
                Kind::Smooth {
                    from,
                    to,
                    started,
                    takes,
                } => {
                    let share = started.elapsed().as_secs_f32() / takes.as_secs_f32();
                    let is_last = share >= 1. || self.window().throttled();
                    let position = match is_last {
                        true => to,
                        false => from + (to - from) * eased(share),
                    };
                    if is_last {
                        self.forget_scroll(&target);
                    }
                    self.window()
                        .scroll_at_once(cx, position, target.downcast::<Element>());
                    if is_last {
                        // Also if the last step was too small to count.
                        self.add_scroll_end(&target);
                    }
                },
                Kind::ByHand { from, moved } => {
                    if moved.elapsed() < REST || self.event_handler().is_touched() {
                        continue;
                    }
                    self.forget_scroll(&target);
                    if !self.snap_after_scroll_by_hand(cx, &target, from) {
                        self.add_scroll_end(&target);
                    }
                },
            }
        }
    }

    /// Moves the boxes that rest at a snap position along with what they are aligned with, after the
    /// layout may have changed.
    pub(crate) fn snap_again(&self, cx: &mut JSContext) {
        if self.snapped_boxes().borrow().is_empty() {
            return;
        }
        let snapped: Vec<_> = self
            .snapped_boxes()
            .borrow()
            .iter()
            .map(|snapped| {
                let root = |element: &Option<Dom<Element>>| {
                    element.as_ref().map(|element| element.as_rooted())
                };
                let (x, y) = &snapped.aligned_with;
                (
                    snapped.target.as_rooted(),
                    (root(x), root(y)),
                    snapped.position,
                )
            })
            .collect();
        for (target, (x, y), before) in snapped {
            if self.is_scrolling(&target) {
                continue;
            }
            let Some(scrolling_box) = self.scrolling_box_of(cx, &target) else {
                self.forget_snapped(&target);
                continue;
            };
            let position = vector_of(&target, cx);
            let Some(to) = scrolling_box.snapped_again(cx, position, before, (x, y)) else {
                self.forget_snapped(&target);
                continue;
            };
            if (to - position).length() >= NOTHING {
                self.window()
                    .scroll_at_once(cx, to, target.downcast::<Element>());
            }
        }
    }

    fn forget_snapped(&self, target: &EventTarget) {
        self.snapped_boxes()
            .borrow_mut()
            .retain(|snapped| &*snapped.target != target);
    }

    fn scrolling_box_of(&self, cx: &mut JSContext, target: &EventTarget) -> Option<ScrollingBox> {
        match target.downcast::<Element>() {
            Some(element) => element.scrolling_box(cx, ScrollContainerQueryFlags::Inclusive),
            None => Some(self.viewport_scrolling_box(cx, ScrollContainerQueryFlags::Inclusive)),
        }
        .filter(|found| found.event_target() == target)
    }

    /// Returns whether the box goes on to a snap position.
    fn snap_after_scroll_by_hand(
        &self,
        cx: &mut JSContext,
        target: &EventTarget,
        from: LayoutVector2D,
    ) -> bool {
        let Some(scrolling_box) = self.scrolling_box_of(cx, target) else {
            return false;
        };
        let position = vector_of(target, cx);
        let intention = match (position - from).length() < MEANT {
            true => ScrollIntention::Position,
            false => ScrollIntention::Direction,
        };
        let to = scrolling_box.snapped(cx, from, position, intention);
        (to - position).length() >= NOTHING &&
            self.start_smooth_scroll(cx, target, None, to, ScrollBehavior::Smooth)
    }
}

/// One of the two directions in which a box scrolls. All positions are those of the box's content.
#[derive(Clone, Copy, Debug)]
struct Axis {
    /// Where the box was.
    from: f32,
    wanted: f32,
    lowest: f32,
    highest: f32,
    /// The size of the box.
    size: f32,
    /// `scroll-padding` at the lower and at the higher end.
    padding: (f32, f32),
}

/// What a box can snap to, in one direction.
#[derive(Clone, Copy, Debug)]
struct Area {
    start: f32,
    end: f32,
    /// None if it does not count in this direction, but in the other.
    align: Option<Align>,
    has_to_stop: bool,
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Align {
    Start,
    Center,
    End,
}

/// An element with a `scroll-snap-align`.
struct SnapArea {
    element: DomRoot<Element>,
    x: Area,
    y: Area,
}

impl Axis {
    fn has_at(&self, area: &Area, position: f32) -> bool {
        self.position_of(area)
            .is_some_and(|found| (found - position).abs() < NOTHING)
    }

    fn position_of(&self, area: &Area) -> Option<f32> {
        let (start, end) = (self.padding.0, self.size - self.padding.1);
        let position = match area.align? {
            Align::Start => area.start - start,
            Align::Center => (area.start + area.end - start - end) / 2.,
            Align::End => area.end - end,
        };
        // Lengths in the layout are 60ths of a pixel, so that a script could find 999.99 for 1000.
        let whole = position.round();
        let position = if (position - whole).abs() < 0.05 { whole } else { position };
        Some(position.clamp(self.lowest, self.highest))
    }

    fn is_visible(&self, area: &Area) -> bool {
        area.end > self.wanted && area.start < self.wanted + self.size
    }

    /// Whether the area is larger than the box and fills it, so that any place in it is good.
    fn is_filled_by(&self, area: &Area) -> bool {
        area.align.is_some() &&
            area.end - area.start > self.size - self.padding.0 - self.padding.1 &&
            area.start <= self.wanted + self.padding.0 + NOTHING &&
            area.end >= self.wanted + self.size - self.padding.1 - NOTHING
    }

    fn snapped<'a>(
        &self,
        areas: impl Iterator<Item = &'a Area> + Clone,
        strictness: ScrollSnapStrictness,
        intention: ScrollIntention,
    ) -> f32 {
        let way = self.wanted - self.from;
        let is_ahead = |position: f32| (position - self.from) * way.signum() >= NOTHING;
        let has_direction = intention == ScrollIntention::Direction && way.abs() >= NOTHING;
        let nearest = |to: f32, only_ahead: bool, only_stops: bool| {
            areas
                .clone()
                .filter(|area| !only_stops || area.has_to_stop)
                .filter_map(|area| self.position_of(area))
                .filter(|position| !only_ahead || is_ahead(*position))
                .min_by(|a, b| (a - to).abs().total_cmp(&(b - to).abs()))
        };
        let mut found = match areas.clone().any(|area| self.is_filled_by(area)) {
            true => Some(self.wanted),
            false => nearest(self.wanted, has_direction, false)
                .or_else(|| nearest(self.wanted, false, false)),
        };
        if has_direction &&
            let Some(stop) = nearest(self.from, true, true) &&
            found.is_none_or(|found| (found - stop) * way.signum() > 0.)
        {
            found = Some(stop);
        }
        match found {
            Some(found)
                if strictness == ScrollSnapStrictness::Mandatory ||
                    (found - self.wanted).abs() <= self.size / 3. =>
            {
                found
            },
            _ => self.wanted,
        }
    }
}

impl ScrollingBox {
    pub(crate) fn event_target(&self) -> &EventTarget {
        match self.target() {
            ScrollingBoxSource::Element(element) => element.upcast(),
            ScrollingBoxSource::Viewport(document) => document.upcast(),
        }
    }

    /// The element whose style counts for this box.
    fn associated_element(&self) -> Option<DomRoot<Element>> {
        match self.target() {
            ScrollingBoxSource::Element(element) => Some(element.clone()),
            ScrollingBoxSource::Viewport(document) => document.GetDocumentElement(),
        }
    }

    /// `scroll-padding` at the top, right, bottom and left, in CSS pixels.
    pub(crate) fn scroll_padding(&self, cx: &mut JSContext) -> [f32; 4] {
        let Some(style) = self
            .associated_element()
            .and_then(|element| element.style(cx))
        else {
            return [0.; 4];
        };
        let size = self.size(cx);
        let used = |value: &NonNegativeLengthPercentageOrAuto, basis: f32| match value {
            NonNegativeLengthPercentageOrAuto::Auto => 0.,
            NonNegativeLengthPercentageOrAuto::LengthPercentage(value) => {
                value.0.to_used_value(Au::from_f32_px(basis)).to_f32_px()
            },
        };
        let padding = style.get_padding();
        [
            used(&padding.scroll_padding_top, size.height),
            used(&padding.scroll_padding_right, size.width),
            used(&padding.scroll_padding_bottom, size.height),
            used(&padding.scroll_padding_left, size.width),
        ]
    }

    /// How this box snaps, and which positions it can have, horizontally and vertically. None if it
    /// does not snap.
    fn snap_axes(
        &self,
        cx: &mut JSContext,
        root: &Element,
        from: LayoutVector2D,
        wanted: LayoutVector2D,
    ) -> Option<(ScrollSnapStrictness, (bool, bool), Axis, Axis)> {
        let snap = root.style(cx)?.get_box().scroll_snap_type;
        if snap.strictness == ScrollSnapStrictness::None {
            return None;
        }
        let is_horizontal = self.writing_mode().is_horizontal();
        let snaps = match snap.axis {
            ScrollSnapAxis::X => (true, false),
            ScrollSnapAxis::Y => (false, true),
            ScrollSnapAxis::Block => (!is_horizontal, is_horizontal),
            ScrollSnapAxis::Inline => (is_horizontal, !is_horizontal),
            ScrollSnapAxis::Both => (true, true),
        };

        let node = match self.target() {
            ScrollingBoxSource::Element(element) => Some(element.upcast::<Node>()),
            ScrollingBoxSource::Viewport(_) => None,
        };
        let content = root.owner_window().scrolling_area_query(cx, node).to_f32();
        let size = self.size(cx);
        let [top, right, bottom, left] = self.scroll_padding(cx);
        let x = Axis {
            from: from.x,
            wanted: wanted.x,
            lowest: content.min_x().min(0.),
            highest: (content.max_x() - size.width).max(0.),
            size: size.width,
            padding: (left, right),
        };
        let y = Axis {
            from: from.y,
            wanted: wanted.y,
            lowest: content.min_y().min(0.),
            highest: (content.max_y() - size.height).max(0.),
            size: size.height,
            padding: (top, bottom),
        };
        Some((snap.strictness, snaps, x, y))
    }

    /// Where the box comes to rest when it is to go to `wanted`.
    /// <https://drafts.csswg.org/css-scroll-snap-1/#choosing>
    pub(crate) fn snapped(
        &self,
        cx: &mut JSContext,
        from: LayoutVector2D,
        wanted: LayoutVector2D,
        intention: ScrollIntention,
    ) -> LayoutVector2D {
        let Some(root) = self.associated_element() else {
            return wanted;
        };
        let document = root.owner_document();
        document.forget_snapped(self.event_target());
        let Some((strictness, (snaps_x, snaps_y), x, y)) =
            self.snap_axes(cx, &root, from, wanted)
        else {
            return wanted;
        };

        let areas = self.snap_areas(cx, &root);
        let visible_x: Vec<_> = areas.iter().filter(|area| y.is_visible(&area.y)).collect();
        let visible_y: Vec<_> = areas.iter().filter(|area| x.is_visible(&area.x)).collect();
        let to = LayoutVector2D::new(
            match snaps_x {
                true => x.snapped(visible_x.iter().map(|area| &area.x), strictness, intention),
                false => wanted.x,
            },
            match snaps_y {
                true => y.snapped(visible_y.iter().map(|area| &area.y), strictness, intention),
                false => wanted.y,
            },
        );

        // What the box is aligned with now: the focused element, or what is aligned in both
        // directions, or the first in the page.
        let in_x = |area: &SnapArea| snaps_x && x.has_at(&area.x, to.x);
        let in_y = |area: &SnapArea| snaps_y && y.has_at(&area.y, to.y);
        let focused = document.GetActiveElement();
        let is_focused = |area: &SnapArea| {
            focused.as_deref().is_some_and(|focused| {
                area.element
                    .upcast::<Node>()
                    .is_inclusive_ancestor_of(focused.upcast())
            })
        };
        let choose = |areas: &[&SnapArea], is_aligned: &dyn Fn(&SnapArea) -> bool| {
            areas
                .iter()
                .filter(|area| is_aligned(area))
                .min_by_key(|area| (!is_focused(area), !(in_x(area) && in_y(area))))
                .map(|area| Dom::from_ref(&*area.element))
        };
        let aligned_with = (choose(&visible_x, &in_x), choose(&visible_y, &in_y));
        if aligned_with.0.is_some() || aligned_with.1.is_some() {
            document.snapped_boxes().borrow_mut().push(SnappedBox {
                target: Dom::from_ref(self.event_target()),
                aligned_with,
                position: to,
            });
        }
        to
    }

    /// Where a box is to go that rested at `before`, aligned with these elements. None if it does not
    /// snap any more, or has been moved away since.
    fn snapped_again(
        &self,
        cx: &mut JSContext,
        position: LayoutVector2D,
        before: LayoutVector2D,
        aligned_with: (Option<DomRoot<Element>>, Option<DomRoot<Element>>),
    ) -> Option<LayoutVector2D> {
        let root = self.associated_element()?;
        let (_, (snaps_x, snaps_y), x, y) = self.snap_axes(cx, &root, position, position)?;
        // The box may only have been moved because its content became smaller.
        let is_there = |axis: &Axis, before: f32| {
            (axis.from - before.clamp(axis.lowest, axis.highest)).abs() < 1.
        };
        if !is_there(&x, before.x) || !is_there(&y, before.y) {
            return None;
        }
        let shift = self.shift_of_areas(cx);
        let mut again = |element: &Option<DomRoot<Element>>| {
            let element = element.as_ref()?;
            self.contains_area(cx, element)
                .then(|| self.snap_area(element, shift))
                .flatten()
        };
        let (area_x, area_y) = (again(&aligned_with.0), again(&aligned_with.1));
        let is_lost = (snaps_x && aligned_with.0.is_some() && area_x.is_none()) ||
            (snaps_y && aligned_with.1.is_some() && area_y.is_none());
        let to = match is_lost {
            false => LayoutVector2D::new(
                area_x
                    .filter(|_| snaps_x)
                    .and_then(|area| x.position_of(&area.x))
                    .unwrap_or(position.x),
                area_y
                    .filter(|_| snaps_y)
                    .and_then(|area| y.position_of(&area.y))
                    .unwrap_or(position.y),
            ),
            // Gone, or without a `scroll-snap-align`: another one takes its place.
            true => {
                return Some(self.snapped(cx, position, position, ScrollIntention::Position));
            },
        };
        let document = root.owner_document();
        for snapped in document.snapped_boxes().borrow_mut().iter_mut() {
            if &*snapped.target == self.event_target() {
                snapped.position = to;
            }
        }
        Some(to)
    }

    /// The boxes inside this one that have a `scroll-snap-align`.
    fn snap_areas(&self, cx: &mut JSContext, root: &Element) -> Vec<SnapArea> {
        let shift = self.shift_of_areas(cx);
        let mut elements = Vec::new();
        // The layout is up to date after the query above.
        let mut nodes = root
            .upcast::<Node>()
            .traverse_preorder_unrooted(cx.no_gc(), ShadowIncluding::Yes);
        nodes.next();
        while let Some(node) = nodes.peek() {
            let Some(element) = node.downcast::<Element>() else {
                nodes.next();
                continue;
            };
            let Some(style) = element.style_without_reflow() else {
                // Not rendered.
                nodes.next_skipping_children();
                continue;
            };
            let align = style.get_box().scroll_snap_align;
            if align.block != ScrollSnapAlignKeyword::None ||
                align.inline != ScrollSnapAlignKeyword::None
            {
                elements.push(DomRoot::from_ref(element));
            }
            nodes.next();
        }
        drop(nodes);
        elements
            .into_iter()
            .filter(|element| self.contains_area(cx, element))
            .filter_map(|element| self.snap_area(&element, shift))
            .collect()
    }

    /// Whether this is the nearest box around the element that scrolls. What is positioned
    /// absolutely can belong to one further out than its parent does.
    fn contains_area(&self, cx: &mut JSContext, element: &Element) -> bool {
        element
            .scrolling_box(cx, ScrollContainerQueryFlags::empty())
            .is_some_and(|found| found.event_target() == self.event_target())
    }

    /// From positions in the window to those in the content of this box.
    fn shift_of_areas(&self, cx: &mut JSContext) -> LayoutVector2D {
        let position = self.scroll_position(cx);
        let origin = match self.target() {
            ScrollingBoxSource::Viewport(_) => Default::default(),
            ScrollingBoxSource::Element(element) => {
                let padding_box = element.upcast::<Node>().padding_box(cx);
                padding_box.unwrap_or_default().origin
            },
        };
        LayoutVector2D::new(
            position.x - origin.x.to_f32_px(),
            position.y - origin.y.to_f32_px(),
        )
    }

    fn snap_area(&self, element: &Element, shift: LayoutVector2D) -> Option<SnapArea> {
        let style = element.style_without_reflow()?;
        let style_of_box = style.get_box();
        let align = style_of_box.scroll_snap_align;
        if align.block == ScrollSnapAlignKeyword::None &&
            align.inline == ScrollSnapAlignKeyword::None
        {
            return None;
        }
        let border_box = element.upcast::<Node>().border_box_without_reflow()?;
        let physical = |keyword, is_flipped| match (keyword, is_flipped) {
            (ScrollSnapAlignKeyword::None, _) => None,
            (ScrollSnapAlignKeyword::Center, _) => Some(Align::Center),
            (ScrollSnapAlignKeyword::Start, false) | (ScrollSnapAlignKeyword::End, true) => {
                Some(Align::Start)
            },
            (ScrollSnapAlignKeyword::Start, true) | (ScrollSnapAlignKeyword::End, false) => {
                Some(Align::End)
            },
        };
        let writing_mode = self.writing_mode();
        let inline = physical(
            align.inline,
            writing_mode.intersects(WritingMode::INLINE_REVERSED),
        );
        let block = physical(align.block, writing_mode.is_vertical_rl());
        let (align_x, align_y) = match writing_mode.is_horizontal() {
            true => (inline, block),
            false => (block, inline),
        };
        let margin = style.get_margin();
        let has_to_stop = style_of_box.scroll_snap_stop == ScrollSnapStop::Always;
        Some(SnapArea {
            element: DomRoot::from_ref(element),
            x: Area {
                start: border_box.min_x().to_f32_px() + shift.x - margin.scroll_margin_left.px(),
                end: border_box.max_x().to_f32_px() + shift.x + margin.scroll_margin_right.px(),
                align: align_x,
                has_to_stop,
            },
            y: Area {
                start: border_box.min_y().to_f32_px() + shift.y - margin.scroll_margin_top.px(),
                end: border_box.max_y().to_f32_px() + shift.y + margin.scroll_margin_bottom.px(),
                align: align_y,
                has_to_stop,
            },
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn axis(from: f32, wanted: f32) -> Axis {
        Axis {
            from,
            wanted,
            lowest: 0.,
            highest: 1000.,
            size: 100.,
            padding: (0., 0.),
        }
    }

    fn areas(stop: bool) -> Vec<Area> {
        (0..11)
            .map(|index| Area {
                start: index as f32 * 100.,
                end: index as f32 * 100. + 100.,
                align: Some(Align::Start),
                has_to_stop: stop,
            })
            .collect()
    }

    #[test]
    fn goes_to_the_nearest_or_onward() {
        use ScrollIntention::{Direction, Position};
        use ScrollSnapStrictness::{Mandatory, Proximity};
        let snapped = |from, wanted, strictness, intention, stop| {
            axis(from, wanted).snapped(areas(stop).iter(), strictness, intention)
        };
        assert_eq!(snapped(0., 30., Mandatory, Position, false), 0.);
        assert_eq!(snapped(0., 30., Mandatory, Direction, false), 100.);
        assert_eq!(snapped(500., 470., Mandatory, Direction, false), 400.);
        assert_eq!(snapped(0., 350., Mandatory, Direction, true), 100.);
        assert_eq!(snapped(0., 340., Mandatory, Position, true), 300.);
        assert_eq!(snapped(0., 350., Proximity, Position, false), 350.);
        assert_eq!(snapped(0., 320., Proximity, Position, false), 300.);
    }

    #[test]
    fn large_areas_can_be_read_to_their_end() {
        let large = Area {
            start: 100.,
            end: 600.,
            align: Some(Align::Start),
            has_to_stop: false,
        };
        let snapped = axis(100., 330.).snapped(
            [large].iter(),
            ScrollSnapStrictness::Mandatory,
            ScrollIntention::Direction,
        );
        assert_eq!(snapped, 330.);
    }
}
