/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use dom_struct::dom_struct;
use html5ever::local_name;
use js::context::JSContext;
use script_bindings::reflector::{Reflector, reflect_dom_object};
use svgtypes::PointsParser;

use crate::dom::bindings::codegen::Bindings::DOMPointReadOnlyBinding::DOMPointReadOnlyMethods;
use crate::dom::bindings::codegen::Bindings::SVGPointListBinding::SVGPointListMethods;
use crate::dom::bindings::error::{Error, Fallible};
use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::element::Element;
use crate::dom::geometry::dompoint::DOMPoint;
use crate::dom::geometry::dompointreadonly::DOMPointReadOnly;
use crate::dom::node::NodeTraits;
use crate::dom::svg::svgelement::SVGElement;

type Point = (f64, f64);

/// <https://svgwg.org/svg2-draft/shapes.html#InterfaceSVGPointList>
///
/// This only knows which element it belongs to, and reads and writes its attribute `points`.
#[dom_struct]
pub(crate) struct SVGPointList {
    reflector_: Reflector,
    element: Dom<SVGElement>,
}

impl SVGPointList {
    pub(crate) fn new(cx: &mut JSContext, element: &SVGElement) -> DomRoot<SVGPointList> {
        reflect_dom_object(
            cx,
            Box::new(SVGPointList {
                reflector_: Reflector::new(),
                element: Dom::from_ref(element),
            }),
            &*element.owner_window(),
        )
    }

    fn points(&self) -> Vec<Point> {
        let element = self.element.upcast::<Element>();
        let value = element.get_attribute_string_value(&local_name!("points"));
        PointsParser::from(value.unwrap_or_default().as_str()).collect()
    }

    fn write(&self, cx: &mut JSContext, points: &[Point]) {
        let value: Vec<_> = points.iter().map(|(x, y)| format!("{x},{y}")).collect();
        self.element.upcast::<Element>().set_string_attribute(
            cx,
            &local_name!("points"),
            value.join(" ").into(),
        );
    }

    fn object(&self, cx: &mut JSContext, (x, y): Point) -> DomRoot<DOMPoint> {
        DOMPoint::new(cx, self.element.owner_window().upcast(), x, y, 0., 1.)
    }

    /// Changes the list, unless there is nothing at `index`.
    fn change(
        &self,
        cx: &mut JSContext,
        index: u32,
        change: impl FnOnce(&mut Vec<Point>, usize) -> Point,
    ) -> Fallible<DomRoot<DOMPoint>> {
        let mut points = self.points();
        let index = index as usize;
        if index >= points.len() {
            return Err(Error::IndexSize(None));
        }
        let point = change(&mut points, index);
        self.write(cx, &points);
        Ok(self.object(cx, point))
    }
}

fn numbers(point: &DOMPoint) -> Point {
    let point: &DOMPointReadOnly = point.upcast();
    (point.X(), point.Y())
}

impl SVGPointListMethods<crate::DomTypeHolder> for SVGPointList {
    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__length>
    fn Length(&self) -> u32 {
        self.points().len() as u32
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__numberOfItems>
    fn NumberOfItems(&self) -> u32 {
        self.Length()
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__clear>
    fn Clear(&self, cx: &mut JSContext) {
        self.write(cx, &[]);
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__initialize>
    fn Initialize(&self, cx: &mut JSContext, item: &DOMPoint) -> DomRoot<DOMPoint> {
        let point = numbers(item);
        self.write(cx, &[point]);
        self.object(cx, point)
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__getItem>
    fn GetItem(&self, cx: &mut JSContext, index: u32) -> Fallible<DomRoot<DOMPoint>> {
        match self.points().get(index as usize) {
            Some(point) => Ok(self.object(cx, *point)),
            None => Err(Error::IndexSize(None)),
        }
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__insertItemBefore>
    fn InsertItemBefore(
        &self,
        cx: &mut JSContext,
        item: &DOMPoint,
        index: u32,
    ) -> DomRoot<DOMPoint> {
        let mut points = self.points();
        let index = (index as usize).min(points.len());
        points.insert(index, numbers(item));
        self.write(cx, &points);
        self.object(cx, numbers(item))
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__replaceItem>
    fn ReplaceItem(
        &self,
        cx: &mut JSContext,
        item: &DOMPoint,
        index: u32,
    ) -> Fallible<DomRoot<DOMPoint>> {
        self.change(cx, index, |points, index| {
            points[index] = numbers(item);
            points[index]
        })
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__removeItem>
    fn RemoveItem(&self, cx: &mut JSContext, index: u32) -> Fallible<DomRoot<DOMPoint>> {
        self.change(cx, index, |points, index| points.remove(index))
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__appendItem>
    fn AppendItem(&self, cx: &mut JSContext, item: &DOMPoint) -> DomRoot<DOMPoint> {
        self.InsertItemBefore(cx, item, u32::MAX)
    }
}
