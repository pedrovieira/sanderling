/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use dom_struct::dom_struct;
use html5ever::LocalName;
use js::context::JSContext;
use script_bindings::reflector::{Reflector, reflect_dom_object};

use crate::dom::bindings::codegen::Bindings::SVGAnimatedNumberBinding::SVGAnimatedNumberMethods;
use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::num::Finite;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::element::Element;
use crate::dom::node::NodeTraits;
use crate::dom::svg::svgelement::{SVGElement, drawn_attribute};
use crate::dom::svg::svglength::parse_number;

/// <https://svgwg.org/svg2-draft/types.html#InterfaceSVGAnimatedNumber>
///
/// This only knows which attribute it stands for, and reads and writes that. All of them are zero
/// if they are not there, and `offset` can be a percentage.
#[dom_struct]
pub(crate) struct SVGAnimatedNumber {
    reflector_: Reflector,
    element: Dom<SVGElement>,
    #[no_trace]
    name: LocalName,
}

impl SVGAnimatedNumber {
    pub(crate) fn new(
        cx: &mut JSContext,
        element: &SVGElement,
        name: LocalName,
    ) -> DomRoot<SVGAnimatedNumber> {
        reflect_dom_object(
            cx,
            Box::new(SVGAnimatedNumber {
                reflector_: Reflector::new(),
                element: Dom::from_ref(element),
                name,
            }),
            &*element.owner_window(),
        )
    }

    fn number(&self, value: Option<&str>) -> Finite<f32> {
        let value = value.unwrap_or_default();
        let number = match value.trim_ascii().strip_suffix('%') {
            Some(number) if &*self.name == "offset" => {
                parse_number(number).map(|number| number / 100.)
            },
            _ => parse_number(value.trim_ascii()),
        };
        Finite::wrap(number.unwrap_or(0.))
    }
}

impl SVGAnimatedNumberMethods<crate::DomTypeHolder> for SVGAnimatedNumber {
    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGAnimatedNumber__baseVal>
    fn BaseVal(&self) -> Finite<f32> {
        let element = self.element.upcast::<Element>();
        self.number(element.get_attribute_string_value(&self.name).as_deref())
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGAnimatedNumber__baseVal>
    fn SetBaseVal(&self, cx: &mut JSContext, value: Finite<f32>) {
        let element = self.element.upcast::<Element>();
        element.set_string_attribute(cx, &self.name, value.to_string().into());
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGAnimatedNumber__animVal>
    fn AnimVal(&self) -> Finite<f32> {
        let value = drawn_attribute(self.element.upcast(), &self.name);
        self.number(value.as_deref())
    }
}
