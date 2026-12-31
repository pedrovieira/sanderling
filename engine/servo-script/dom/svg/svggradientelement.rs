/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use dom_struct::dom_struct;
use html5ever::{LocalName, Prefix};
use js::context::JSContext;
use stylo_dom::ElementState;

use crate::dom::bindings::root::{DomRoot, MutNullableDom};
use crate::dom::bindings::codegen::Bindings::SVGGradientElementBinding::SVGGradientElementMethods;
use crate::dom::svg::svganimatedstring::SVGAnimatedString;
use crate::dom::svg::svganimatedtransformlist::SVGAnimatedTransformList;
use crate::dom::bindings::inheritance::Castable;
use crate::dom::document::Document;
use crate::dom::node::virtualmethods::VirtualMethods;
use crate::dom::svg::svgelement::SVGElement;

#[dom_struct]
pub(crate) struct SVGGradientElement {
    svgelement: SVGElement,
    href: MutNullableDom<SVGAnimatedString>,
    transform: MutNullableDom<SVGAnimatedTransformList>,
}

impl SVGGradientElement {
    pub(crate) fn new_inherited(
        tag_name: LocalName,
        prefix: Option<Prefix>,
        document: &Document,
    ) -> SVGGradientElement {
        SVGGradientElement::new_inherited_with_state(
            ElementState::empty(),
            tag_name,
            prefix,
            document,
        )
    }

    pub(crate) fn new_inherited_with_state(
        state: ElementState,
        tag_name: LocalName,
        prefix: Option<Prefix>,
        document: &Document,
    ) -> SVGGradientElement {
        SVGGradientElement {
            svgelement: SVGElement::new_inherited_with_state(state, tag_name, prefix, document),
            href: Default::default(),
            transform: Default::default(),
        }
    }
}

impl SVGGradientElementMethods<crate::DomTypeHolder> for SVGGradientElement {
    /// <https://svgwg.org/svg2-draft/linking.html#__svg__SVGURIReference__href>
    fn Href(&self, cx: &mut JSContext) -> DomRoot<SVGAnimatedString> {
        self.href
            .or_init(|| SVGAnimatedString::new(cx, self.upcast(), html5ever::local_name!("href")))
    }

    /// <https://svgwg.org/svg2-draft/pservers.html#__svg__SVGGradientElement__gradientTransform>
    fn GradientTransform(&self, cx: &mut JSContext) -> DomRoot<SVGAnimatedTransformList> {
        self.transform
            .or_init(|| SVGAnimatedTransformList::new(cx, self.upcast()))
    }
}

impl VirtualMethods for SVGGradientElement {
    fn super_type(&self) -> Option<&dyn VirtualMethods> {
        Some(self.upcast::<SVGElement>() as &dyn VirtualMethods)
    }
}
