/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::cell::RefCell;

use dom_struct::dom_struct;
use js::context::JSContext;
use script_bindings::reflector::reflect_dom_object;
use style::shared_lock::ToCssWithGuard;
use style::stylesheets::{CssRule as StyleCssRule, CssRuleType};

use super::cssrule::{CSSRule, SpecificCSSRule};
use super::cssstylesheet::CSSStyleSheet;
use crate::dom::bindings::root::DomRoot;
use crate::dom::bindings::str::DOMString;
use crate::dom::cssgroupingrule::CSSGroupingRule;
use crate::dom::window::Window;

/// Sanderling: a stand-in for a CSS rule whose own CSSOM interface Sanderling does not implement
/// yet, such as `@counter-style`. It keeps the parsed rule so that `type` and `cssText` still work
/// and `cssRules` has every rule. When a real interface for the rule is added, map
/// that rule's variant to it in [`CSSRule::new_specific`] instead of here.
#[dom_struct]
pub(crate) struct CSSUnsupportedRule {
    css_rule: CSSRule,
    #[ignore_malloc_size_of = "Stylo"]
    #[no_trace]
    rule: RefCell<StyleCssRule>,
}

impl CSSUnsupportedRule {
    fn new_inherited(
        parent_rule: Option<&CSSGroupingRule>,
        parent_stylesheet: &CSSStyleSheet,
        rule: StyleCssRule,
    ) -> CSSUnsupportedRule {
        CSSUnsupportedRule {
            css_rule: CSSRule::new_inherited(parent_rule, parent_stylesheet),
            rule: RefCell::new(rule),
        }
    }

    pub(crate) fn new(
        cx: &mut JSContext,
        window: &Window,
        parent_rule: Option<&CSSGroupingRule>,
        parent_stylesheet: &CSSStyleSheet,
        rule: StyleCssRule,
    ) -> DomRoot<CSSUnsupportedRule> {
        reflect_dom_object(
            cx,
            Box::new(CSSUnsupportedRule::new_inherited(
                parent_rule,
                parent_stylesheet,
                rule,
            )),
            window,
        )
    }

    pub(crate) fn update_rule(&self, rule: StyleCssRule) {
        *self.rule.borrow_mut() = rule;
    }
}

impl SpecificCSSRule for CSSUnsupportedRule {
    fn ty(&self) -> CssRuleType {
        self.rule.borrow().rule_type()
    }

    fn get_css(&self) -> DOMString {
        let guard = self.css_rule.shared_lock().read();
        self.rule.borrow().to_css_string(&guard).into()
    }
}
