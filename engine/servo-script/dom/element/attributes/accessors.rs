/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::sync::LazyLock;

use html5ever::{LocalName, Namespace, local_name, ns};
use js::context::JSContext;
use servo_arc::Arc as ServoArc;
use style::attr::AttrValue;
use stylo_atoms::Atom;

use crate::dom::attr::is_relevant_attribute;
use crate::dom::bindings::codegen::UnionTypes::{TrustedHTMLOrString, TrustedScriptURLOrUSVString};
use crate::dom::bindings::inheritance::{Castable, ElementTypeId, HTMLElementTypeId, NodeTypeId};
use crate::dom::bindings::str::{DOMString, USVString};
use crate::dom::element::{AttributeMutation, Element};
use crate::dom::element::attributes::storage::AttrRef;
use crate::dom::element::storage::{
    AttrName, AttrValueRef, AttributesBorrow, ContentAttributeData,
};
use crate::dom::node::virtualmethods::vtable_for;
use crate::dom::node::{Node, NodeTraits};

static EMPTY_CONTENTATTRIBUTE_DATA: LazyLock<ContentAttributeData> =
    LazyLock::new(|| ContentAttributeData {
        identifier: AttrName::new(local_name!(""), local_name!(""), ns!(), None),
        value: AttrValue::Atom(atom!("")),
    });

pub(crate) struct AttrStrRefInner<'a> {
    attributes_borrow: AttributesBorrow<'a>,
    position: usize,
}

/// A reference to an attribute string value as that keeps the element's attributes
/// borrowed while it is still alive. To convert this value to a `&str` use
/// `value().as_ref()`.
///
/// This contains an `Option` in able to support the `Default` attribute, which allows
/// treating a missing attribute as an empty string. This is kind of value is *only*
/// created by `Default`, never returned from the attribute getter.
#[derive(Default)]
pub(crate) struct AttrStrRef<'a>(Option<AttrStrRefInner<'a>>);

impl<'a> AttrStrRef<'a> {
    /// Create a new [`AttrStrRef`] for the attribute named by `local_name`. Returns None
    /// if the attribute was not found.
    pub(in crate::dom::element) fn maybe_new(
        attrs: AttributesBorrow<'a>,
        namespace: &Namespace,
        local_name: &LocalName,
    ) -> Option<AttrStrRef<'a>> {
        let position = attrs.iter().position(|attribute| {
            attribute.local_name() == local_name && attribute.namespace() == namespace
        });
        position.map(|position| {
            AttrStrRef(Some(AttrStrRefInner {
                attributes_borrow: attrs,
                position,
            }))
        })
    }

    /// Return the `AttrRef` from the `AttrStrRef`.
    pub(crate) fn as_attr_ref<'b>(&'b self) -> AttrRef<'b> {
        if let Some(inner) = &self.0 {
            inner.attributes_borrow.get(inner.position).unwrap()
        } else {
            AttrRef::Raw(&EMPTY_CONTENTATTRIBUTE_DATA)
        }
    }

    /// Return the [`AttrValueRef`] that underlies this [`AttrStrRef`].
    pub(crate) fn value(&self) -> AttrValueRef<'_> {
        self.as_attr_ref().value()
    }

    pub(crate) fn is_empty(&self) -> bool {
        if let Some(inner) = self.0.as_ref() {
            inner
                .attributes_borrow
                .get(inner.position)
                .unwrap()
                .value()
                .is_empty()
        } else {
            true
        }
    }

    pub(crate) fn eq_ignore_ascii_case(&self, other: &str) -> bool {
        if let Some(inner) = self.0.as_ref() {
            let attr_ref = inner.attributes_borrow.get(inner.position).unwrap();
            let value = attr_ref.value();
            value.eq_ignore_ascii_case(other)
        } else {
            other.is_empty()
        }
    }
}

impl Element {
    /// Callers should convert the `LocalName` to ASCII lowercase before calling.
    /// Consider using `get_attribute_string_ref`.
    /// <https://dom.spec.whatwg.org/#concept-element-attributes-get-by-name>
    pub(crate) fn get_attribute_string_value(&self, local_name: &LocalName) -> Option<String> {
        // Step 1. If element is in the HTML namespace and its node document is an HTML document,
        // then set qualifiedName to qualifiedName in ASCII lowercase.
        debug_assert_eq!(
            *local_name,
            local_name.to_ascii_lowercase(),
            "All namespace-less attribute accesses should use a lowercase ASCII name"
        );

        self.get_attribute_string_value_with_namespace(&ns!(), local_name)
    }

    /// This returns an attribute reference that can be seen as a `&str`. This keeps the borrow on attributes alive.
    /// Callers should convert the `LocalName` to ASCII lowercase before calling.
    pub(crate) fn get_attribute_string_ref<'a>(
        &'a self,
        local_name: &LocalName,
    ) -> Option<AttrStrRef<'a>> {
        debug_assert_eq!(
            *local_name,
            local_name.to_ascii_lowercase(),
            "All namespace-less attribute accesses should use a lowercase ASCII name"
        );
        self.attribute_str_ref(&ns!(), local_name)
    }

    pub(crate) fn get_attribute_string_value_with_namespace(
        &self,
        namespace: &Namespace,
        local_name: &LocalName,
    ) -> Option<String> {
        self.with_attribute(namespace, local_name, |attribute| {
            String::from(&**attribute.value())
        })
    }

    pub(crate) fn get_int_attribute(&self, local_name: &LocalName, default: i32) -> i32 {
        self.with_attribute(&ns!(), local_name, |attribute| {
            if let AttrValue::Int(_, value) = *attribute.value() {
                value
            } else {
                unreachable!("Expected an AttrValue::Int: implement parse_plain_attribute")
            }
        })
        .unwrap_or(default)
    }

    pub(crate) fn set_atomic_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: DOMString,
    ) {
        self.set_attribute(cx, local_name, AttrValue::from_atomic(value.into()));
    }

    pub(crate) fn set_bool_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: bool,
    ) {
        if self.has_attribute(local_name) == value {
            return;
        }
        if value {
            self.set_string_attribute(cx, local_name, DOMString::new());
        } else {
            self.remove_attribute_no_return(cx, &ns!(), local_name);
        }
    }

    pub(crate) fn get_url_attribute(&self, local_name: &LocalName) -> USVString {
        let Some(value) = self.get_attribute_string_ref(local_name) else {
            return Default::default();
        };
        self.owner_document()
            .encoding_parse_a_url(&value.as_attr_ref().value())
            .map(|parsed| USVString(parsed.into_string()))
            .unwrap_or_else(|_| USVString(value.as_attr_ref().value().to_string()))
    }

    pub(crate) fn set_url_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: USVString,
    ) {
        self.set_attribute(cx, local_name, AttrValue::String(value.into()));
    }

    pub(crate) fn get_trusted_type_url_attribute(
        &self,
        local_name: &LocalName,
    ) -> TrustedScriptURLOrUSVString {
        let Some(value) = self.get_attribute_string_ref(local_name) else {
            return TrustedScriptURLOrUSVString::USVString(USVString::default());
        };
        let value_ref = value.as_attr_ref();
        self.owner_document()
            .encoding_parse_a_url(&value_ref.value())
            .map(|parsed| TrustedScriptURLOrUSVString::USVString(USVString(parsed.into_string())))
            .unwrap_or_else(|_| {
                TrustedScriptURLOrUSVString::USVString(USVString(value_ref.value().to_string()))
            })
    }

    pub(crate) fn get_trusted_html_attribute(&self, local_name: &LocalName) -> TrustedHTMLOrString {
        TrustedHTMLOrString::String(self.get_string_attribute(local_name))
    }

    pub(crate) fn get_string_attribute(&self, local_name: &LocalName) -> DOMString {
        self.get_attribute_string_value(local_name)
            .map(|value| value.into())
            .unwrap_or_default()
    }

    pub(crate) fn set_string_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: DOMString,
    ) {
        self.set_attribute(cx, local_name, value.str().to_string().into());
    }

    /// Used for string attribute reflections where absence of the attribute returns `null`,
    /// e.g. `element.ariaLabel` returning `null` when the `aria-label` attribute is absent.
    pub(crate) fn get_nullable_string_attribute(
        &self,
        local_name: &LocalName,
    ) -> Option<DOMString> {
        if self.has_attribute(local_name) {
            Some(self.get_string_attribute(local_name))
        } else {
            None
        }
    }

    /// Used for string attribute reflections where setting `null`/`undefined` removes the
    /// attribute, e.g. `element.ariaLabel = null` removing the `aria-label` attribute.
    pub(crate) fn set_nullable_string_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: Option<DOMString>,
    ) {
        match value {
            Some(val) => {
                self.set_string_attribute(cx, local_name, val);
            },
            None => {
                self.remove_attribute_no_return(cx, &ns!(), local_name);
            },
        }
    }

    pub(crate) fn set_nullable_tokenlist_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: Option<DOMString>,
    ) {
        match value {
            Some(string_value) => {
                self.set_tokenlist_attribute(cx, local_name, string_value);
            },
            None => {
                self.remove_attribute_no_return(cx, &ns!(), local_name);
            },
        }
    }

    /// Returns true if any attribute in the tokenlist fulfill `f`. Equivalent to
    /// `get_tokenlist_attribute(name).iter().any(f)`.
    pub(crate) fn any_tokenlist_attribute(
        &self,
        local_name: &LocalName,
        f: impl Fn(&Atom) -> bool,
    ) -> bool {
        self.with_tokenlist_attribute(local_name, |tokens| tokens.iter().any(f))
            .unwrap_or(false)
    }

    /// Same as `get_tokenlist_attribute(local_name).iter().map(f)`, but avoids
    /// allocating a `Vec`. Use when the tokens are only read by `f`.
    pub(crate) fn with_tokenlist_attribute<R>(
        &self,
        local_name: &LocalName,
        f: impl FnOnce(&[Atom]) -> R,
    ) -> Option<R> {
        self.with_attribute(&ns!(), local_name, |attribute| {
            f(attribute.value().as_tokens())
        })
    }

    pub(crate) fn get_tokenlist_attribute(&self, local_name: &LocalName) -> Vec<Atom> {
        self.with_attribute(&ns!(), local_name, |attribute| {
            attribute.value().as_tokens().to_vec()
        })
        .unwrap_or_default()
    }

    pub(crate) fn set_tokenlist_attribute(
        &self,
        cx: &mut JSContext,
        local_name: &LocalName,
        value: DOMString,
    ) {
        self.set_attribute(
            cx,
            local_name,
            AttrValue::from_serialized_tokenlist(value.into()),
        );
    }

    pub(crate) fn get_uint_attribute(&self, local_name: &LocalName, default: u32) -> u32 {
        self.with_attribute(&ns!(), local_name, |attribute| {
            if let AttrValue::UInt(_, value) = *attribute.value() {
                value
            } else {
                unreachable!("Expected an AttrValue::Int: implement parse_plain_attribute")
            }
        })
        .unwrap_or(default)
    }

    /// Ensure that for styles, we clone the already-parsed property declaration block.
    /// This does two things:
    /// 1. It uses the same fast-path as CSSStyleDeclaration
    /// 2. It also avoids the CSP checks when cloning (it shouldn't run any when cloning
    ///    existing valid attributes)
    fn compute_attribute_value_with_style_fast_path(&self, attr: AttrRef<'_>) -> AttrValue {
        if *attr.local_name() == local_name!("style") {
            let document = self.owner_document();

            if let AttrValue::Declaration {
                block,
                lock,
                serialization,
            } = &*attr.value()
            {
                // Even though the property declaration block inside this AttrValue will
                // be replaced, the serialization will be exactly the same, so preserve
                // that instead of re-serializing.
                let cloned_block = block.read_with(&lock.read()).clone();
                return AttrValue::Declaration {
                    block: ServoArc::new(lock.wrap(cloned_block)),
                    lock: lock.clone(),
                    serialization: serialization.clone(),
                };
            }

            if let Some(ref pdb) = *self.style_attribute().borrow() {
                let shared_lock = document.style_shared_author_lock();
                let new_pdb = pdb.read_with(&shared_lock.read()).clone();
                return AttrValue::Declaration {
                    block: ServoArc::new(shared_lock.wrap(new_pdb)),
                    lock: shared_lock.clone(),
                    // The style attribute was not set via a declaration, so try to
                    // preserve any serialization that existed before instead of
                    // re-serializing.
                    serialization: (**attr.value()).to_owned().into(),
                };
            }
        }

        attr.value().clone()
    }

    /// <https://dom.spec.whatwg.org/#concept-node-clone>
    pub(crate) fn copy_all_attributes_to_other_element(
        &self,
        cx: &mut JSContext,
        target_element: &Element,
    ) {
        // Step 2.5. For each attribute of node’s attribute list:
        let attribute_count = self.attrs().borrow().len();
        target_element.attrs().reserve_exact(attribute_count);
        for attr in self.attrs().borrow().iter() {
            // Step 2.5.1. Let copyAttribute be the result of cloning a single node given attribute, document, and null.
            let new_value = self.compute_attribute_value_with_style_fast_path(attr);
            // Step 2.5.2. Append copyAttribute to copy.
            target_element.push_new_attribute(
                cx,
                attr.local_name().clone(),
                new_value,
                attr.name().clone(),
                attr.namespace().clone(),
                attr.prefix().cloned(),
            );
        }
    }

    /// Sanderling: fast attribute copy onto a brand-new detached element during `Node::clone`.
    /// Copies `subtree_filter` bits directly in O(1), skips `will_mutate_attr` and
    /// `MutationObserver`, updates `id_attribute`/`style_attribute` directly, and skips
    /// `attribute_mutated` virtual dispatch for inert attributes (`class`, `data-*`, `aria-*`).
    pub(crate) fn copy_attributes_detached(
        &self,
        cx: &mut JSContext,
        target_element: &Element,
    ) {
        debug_assert!(!target_element.upcast::<Node>().is_connected());
        debug_assert!(!target_element.upcast::<Node>().is_in_a_document_tree());
        debug_assert!(!target_element.upcast::<Node>().is_in_a_shadow_tree());
        debug_assert!(!target_element.is_custom());

        // Copy bloom bits directly in O(1) instead of rehashing every attribute and class token.
        target_element.merge_child_subtree_filter(self.subtree_filter());

        let attrs = self.attrs().borrow();
        let attribute_count = attrs.len();
        if attribute_count == 0 {
            return;
        }
        target_element.attrs().reserve_exact(attribute_count);

        let is_track = matches!(
            target_element.upcast::<Node>().type_id(),
            NodeTypeId::Element(ElementTypeId::HTMLElement(
                HTMLElementTypeId::HTMLTrackElement
            ))
        );

        for attr in attrs.iter() {
            let local_name = attr.local_name();
            let namespace = attr.namespace();
            let new_value = self.compute_attribute_value_with_style_fast_path(attr);
            let identifier = AttrName::new(
                local_name.clone(),
                attr.name().clone(),
                namespace.clone(),
                attr.prefix().cloned(),
            );
            let index = target_element.attrs().push_raw(ContentAttributeData {
                identifier: identifier.clone(),
                value: new_value,
            });
            let attr_ref = AttrRef::Stored {
                storage: target_element.attrs(),
                identifier: &identifier,
                index,
            };
            target_element.note_for_hiding(cx.no_gc(), attr_ref);

            if !is_relevant_attribute(namespace, local_name) {
                continue;
            }

            if *namespace == ns!() {
                if *local_name == local_name!("class") ||
                    local_name.starts_with("data-") ||
                    local_name.starts_with("aria-")
                {
                    continue;
                }
                if *local_name == local_name!("id") && !is_track {
                    let id = {
                        let val = attr_ref.value();
                        let atom = val.as_atom();
                        if *atom != atom!("") {
                            Some(atom.clone())
                        } else {
                            None
                        }
                    };
                    target_element.set_id_attribute_detached(id, cx.no_gc());
                    continue;
                }
                if *local_name == local_name!("style") {
                    let style_block = match *attr_ref.value() {
                        AttrValue::Declaration { ref block, .. } => Some(block.clone()),
                        _ => None,
                    };
                    if let Some(block) = style_block {
                        *target_element.style_attribute().borrow_mut() = Some(block);
                        continue;
                    }
                }
            }

            vtable_for(target_element.upcast()).attribute_mutated(
                cx,
                attr_ref,
                AttributeMutation::Set(None),
            );
        }
    }
}
