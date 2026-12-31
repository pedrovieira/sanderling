/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use dom_struct::dom_struct;
use js::context::JSContext;
use kurbo::Affine;
use script_bindings::cell::DomRefCell;
use script_bindings::reflector::{Reflector, reflect_dom_object};

use crate::dom::bindings::codegen::Bindings::DOMMatrixBinding::DOMMatrix2DInit;
use crate::dom::bindings::codegen::Bindings::SVGTransformListBinding::SVGTransformListMethods;
use crate::dom::bindings::error::{Error, Fallible};
use crate::dom::bindings::inheritance::Castable;
use crate::dom::bindings::root::{Dom, DomRoot};
use crate::dom::element::Element;
use crate::dom::node::NodeTraits;
use crate::dom::svg::geometry::{TransformFunction, transform_functions, transform_name};
use crate::dom::svg::svgelement::{SVGElement, drawn_attribute};
use crate::dom::svg::svgtransform::{SVGTransform, matrix_function};

/// <https://svgwg.org/svg2-draft/coords.html#InterfaceSVGTransformList>
///
/// The attribute `transform` of the element decides. The objects for its functions are kept until
/// something else changes it, so that changes to them reach the attribute.
#[dom_struct]
pub(crate) struct SVGTransformList {
    reflector_: Reflector,
    element: Dom<SVGElement>,
    items: DomRefCell<Vec<Dom<SVGTransform>>>,
    /// The value of the attribute that `items` stands for.
    value: DomRefCell<Option<String>>,
    /// Whether this is what animations make of the attribute. That cannot be written.
    is_animated: bool,
}

impl SVGTransformList {
    pub(crate) fn new(
        cx: &mut JSContext,
        element: &SVGElement,
        is_animated: bool,
    ) -> DomRoot<SVGTransformList> {
        reflect_dom_object(
            cx,
            Box::new(SVGTransformList {
                reflector_: Reflector::new(),
                element: Dom::from_ref(element),
                items: Default::default(),
                value: Default::default(),
                is_animated,
            }),
            &*element.owner_window(),
        )
    }

    /// Reads the attribute, if it has changed.
    #[cfg_attr(crown, allow(crown::unrooted_must_root))]
    fn read(&self, cx: &mut JSContext) {
        let element = self.element.upcast::<Element>();
        let name = transform_name(element);
        let value = if self.is_animated {
            drawn_attribute(element, &name)
        } else {
            element
                .get_attribute_string_value(&name)
                .map(|value| value.to_string())
        };
        if *self.value.borrow() == value {
            return;
        }
        let window = self.element.owner_window();
        for item in self.items.borrow_mut().drain(..) {
            item.set_list(None);
        }
        for function in transform_functions(value.as_deref().unwrap_or_default()) {
            let item = SVGTransform::new(cx, &window, function);
            item.set_list(Some(self));
            self.items.borrow_mut().push(Dom::from_ref(&item));
        }
        *self.value.borrow_mut() = value;
    }

    /// Writes the attribute after a change.
    pub(crate) fn write(&self, cx: &mut JSContext) {
        if self.is_animated {
            // Reads it again.
            *self.value.borrow_mut() = Some(String::new());
            return;
        }
        let texts: Vec<_> = (self.items.borrow().iter())
            .map(|item| item.function().text)
            .collect();
        let value = texts.join(" ");
        *self.value.borrow_mut() = Some(value.clone());
        let element = self.element.upcast::<Element>();
        element.set_string_attribute(cx, &transform_name(element), value.into());
    }

    /// The item itself, or a copy if it is in a list already.
    fn own(&self, cx: &mut JSContext, item: &SVGTransform) -> DomRoot<SVGTransform> {
        let item = match item.list() {
            Some(_) => {
                let window = self.element.owner_window();
                SVGTransform::new(cx, &window, item.function())
            },
            None => DomRoot::from_ref(item),
        };
        item.set_list(Some(self));
        item
    }

    fn len(&self) -> usize {
        self.items.borrow().len()
    }

    #[cfg_attr(crown, allow(crown::unrooted_must_root))]
    fn remove(&self, index: usize) -> DomRoot<SVGTransform> {
        let item = self.items.borrow_mut().remove(index);
        item.set_list(None);
        DomRoot::from_ref(&item)
    }
}

impl SVGTransformListMethods<crate::DomTypeHolder> for SVGTransformList {
    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__length>
    fn Length(&self, cx: &mut JSContext) -> u32 {
        self.read(cx);
        self.len() as u32
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__numberOfItems>
    fn NumberOfItems(&self, cx: &mut JSContext) -> u32 {
        self.Length(cx)
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__clear>
    fn Clear(&self, cx: &mut JSContext) {
        self.read(cx);
        while self.len() > 0 {
            self.remove(self.len() - 1);
        }
        self.write(cx);
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__initialize>
    fn Initialize(&self, cx: &mut JSContext, item: &SVGTransform) -> DomRoot<SVGTransform> {
        let item = match item.list() {
            Some(_) => {
                let window = self.element.owner_window();
                SVGTransform::new(cx, &window, item.function())
            },
            None => DomRoot::from_ref(item),
        };
        self.Clear(cx);
        self.AppendItem(cx, &item)
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__getItem>
    fn GetItem(&self, cx: &mut JSContext, index: u32) -> Fallible<DomRoot<SVGTransform>> {
        self.read(cx);
        let items = self.items.borrow();
        let Some(item) = items.get(index as usize) else {
            return Err(Error::IndexSize(None));
        };
        Ok(DomRoot::from_ref(item))
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__insertItemBefore>
    fn InsertItemBefore(
        &self,
        cx: &mut JSContext,
        item: &SVGTransform,
        index: u32,
    ) -> DomRoot<SVGTransform> {
        self.read(cx);
        let item = self.own(cx, item);
        let index = (index as usize).min(self.len());
        self.items.borrow_mut().insert(index, Dom::from_ref(&item));
        self.write(cx);
        item
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__replaceItem>
    fn ReplaceItem(
        &self,
        cx: &mut JSContext,
        item: &SVGTransform,
        index: u32,
    ) -> Fallible<DomRoot<SVGTransform>> {
        self.read(cx);
        if index as usize >= self.len() {
            return Err(Error::IndexSize(None));
        }
        let item = self.own(cx, item);
        self.remove(index as usize);
        // This is the same item if it was here before.
        item.set_list(Some(self));
        self.items
            .borrow_mut()
            .insert(index as usize, Dom::from_ref(&item));
        self.write(cx);
        Ok(item)
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__removeItem>
    fn RemoveItem(&self, cx: &mut JSContext, index: u32) -> Fallible<DomRoot<SVGTransform>> {
        self.read(cx);
        if index as usize >= self.len() {
            return Err(Error::IndexSize(None));
        }
        let item = self.remove(index as usize);
        self.write(cx);
        Ok(item)
    }

    /// <https://svgwg.org/svg2-draft/types.html#__svg__SVGNameList__appendItem>
    fn AppendItem(&self, cx: &mut JSContext, item: &SVGTransform) -> DomRoot<SVGTransform> {
        self.InsertItemBefore(cx, item, u32::MAX)
    }

    /// <https://svgwg.org/svg2-draft/coords.html#__svg__SVGTransformList__createSVGTransformFromMatrix>
    fn CreateSVGTransformFromMatrix(
        &self,
        cx: &mut JSContext,
        matrix: &DOMMatrix2DInit,
    ) -> Fallible<DomRoot<SVGTransform>> {
        let window = self.element.owner_window();
        Ok(SVGTransform::new(cx, &window, matrix_function(matrix)?))
    }

    /// <https://svgwg.org/svg2-draft/coords.html#__svg__SVGTransformList__consolidate>
    fn Consolidate(&self, cx: &mut JSContext) -> Option<DomRoot<SVGTransform>> {
        self.read(cx);
        if self.len() == 0 {
            return None;
        }
        let matrix = (self.items.borrow().iter())
            .fold(Affine::IDENTITY, |all, item| all * item.function().matrix);
        let window = self.element.owner_window();
        let item = SVGTransform::new(cx, &window, TransformFunction::from_matrix(matrix));
        Some(self.Initialize(cx, &item))
    }
}
