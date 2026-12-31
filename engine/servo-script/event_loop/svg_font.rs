/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::sync::{Arc, Mutex};

use app_units::Au;
use fonts::{
    FallbackFontSelectionOptions, FontContext, FontDescriptor, FontFamilyDescriptor,
    FontSearchScope, FontTemplateRefMethods, fallback_font_families,
};
use icu_locale_core::subtags::Language;
use net_traits::image_cache::FontResolver;
use resvg::usvg::{Font, FontFamily, FontStretch, FontStyle, fontdb};
use rustc_hash::FxHashMap;
use style::computed_values::font_optical_sizing::T as FontOpticalSizing;
use style::properties::longhands::font_variant_caps::computed_value::T as FontVariantCaps;
use style::values::computed::font::{
    FamilyName, FontFamilyNameSyntax, GenericFontFamily, SingleFontFamily,
};
use style::values::computed::{
    FontStyle as ServoFontStyle, FontSynthesis, FontWeight, FontWidth as ServoFontWidth,
};
use webrender_api::FontVariation;

/// The data of a font, and the number of the font in it.
type FontFile = (Arc<dyn AsRef<[u8]> + Send + Sync>, usize);

/// Sanderling: finds a font in the database, or adds it. Each drawing has a database of its own,
/// so an id must not be kept for the next one: there it belongs to another font or to none.
fn id_in_database(
    (data, index): &FontFile,
    database: &mut Arc<fontdb::Database>,
) -> Option<fontdb::ID> {
    let known = database.faces().find(|face| {
        face.index as usize == *index &&
            matches!(&face.source, fontdb::Source::Binary(other) if
                std::ptr::eq((**other).as_ref(), (**data).as_ref()))
    });
    if let Some(face) = known {
        return Some(face.id);
    }
    let ids =
        Arc::make_mut(database).load_font_source(fontdb::Source::Binary(data.clone()));
    ids.get(*index).copied()
}

/// Sanderling: which font this is, as long as it is in memory.
fn address(data: &(dyn AsRef<[u8]> + Send + Sync), index: usize) -> (usize, usize) {
    (data.as_ref().as_ptr() as usize, index)
}

/// Used to dynamically query fonts used in SVGs and insert them into the fontDB used when rasterizing.
#[derive(MallocSizeOf)]
pub struct SvgFontResolver {
    /// The fonts that are known for characters which the font of a text does not have.
    #[ignore_malloc_size_of = "The fonts are shared"]
    fallback_cache: Mutex<FxHashMap<char, Vec<FontFile>>>,
    /// Sanderling: what texts have asked for when they got a font of a family with several files for
    /// different characters. The other files have the characters that are missing in this one.
    #[ignore_malloc_size_of = "Small"]
    split_families: Mutex<FxHashMap<(usize, usize), (FontDescriptor, FontFamilyDescriptor)>>,
    #[conditional_malloc_size_of]
    context: Arc<FontContext>,
}

impl SvgFontResolver {
    pub(crate) fn new(context: Arc<FontContext>) -> Self {
        Self {
            fallback_cache: Mutex::new(FxHashMap::default()),
            split_families: Mutex::new(FxHashMap::default()),
            context,
        }
    }

    /// Insert the font into the database.
    fn insert_into_database(
        &self,
        font: &Font,
        database: &mut Arc<fontdb::Database>,
    ) -> Option<fontdb::ID> {
        let font_descriptor = font_to_fontdescriptor(font);

        let families = font.families().iter().map(|family| {
            FontFamilyDescriptor::new(fontfamily_to_singlefontfamily(family), FontSearchScope::Any)
        });
        // Sanderling: without any of its fonts, text shows in the browser's own font. The drawing
        // library would leave it out.
        let default_family = FontFamilyDescriptor::new(
            SingleFontFamily::Generic(GenericFontFamily::None),
            FontSearchScope::Local,
        );
        for family_descriptor in families.chain([default_family]) {
            let templates = self
                .context
                .matching_templates(&font_descriptor, &family_descriptor);
            let is_split = templates.len() > 1;
            // Sanderling: of several files for different characters, the one with the usual letters.
            let Some(font_template) = templates
                .iter()
                .find(|template| template.char_in_unicode_range('a'))
                .or(templates.first())
                .cloned()
            else {
                log::debug!(
                    "Cannot find matching font_template from font {font:?}, font-descriptor {font_descriptor:?}, family_descriptor: {family_descriptor:?}"
                );
                continue;
            };

            let Some(font_ref) = self.context.font(font_template, &font_descriptor) else {
                continue;
            };

            let Ok(data_and_index) = font_ref.font_data_and_index() else {
                continue;
            };
            let file: FontFile = (
                Arc::new(data_and_index.data.clone()),
                data_and_index.index as usize,
            );
            if let Some(id) = id_in_database(&file, database) {
                if is_split {
                    self.split_families.lock().unwrap().insert(
                        address(&*file.0, file.1),
                        (font_descriptor.clone(), family_descriptor),
                    );
                }
                return Some(id);
            }
        }

        None
    }

    /// Sanderling: the font for this character that belongs to the same family as one of `others`.
    fn font_of_same_family(
        &self,
        character: char,
        others: &[fontdb::ID],
        database: &mut Arc<fontdb::Database>,
    ) -> Option<fontdb::ID> {
        let (descriptor, family) = others.iter().find_map(|id| {
            let face = database.face(*id)?;
            let fontdb::Source::Binary(data) = &face.source else {
                return None;
            };
            let address = address(&**data, face.index as usize);
            self.split_families.lock().unwrap().get(&address).cloned()
        })?;
        for template in self.context.matching_templates(&descriptor, &family) {
            if !template.char_in_unicode_range(character) {
                continue;
            }
            let Some(font) = self.context.font(template, &descriptor) else {
                continue;
            };
            if !font.has_glyph_for(character) {
                continue;
            }
            let Ok(data_and_index) = font.font_data_and_index() else {
                continue;
            };
            let file: FontFile = (
                Arc::new(data_and_index.data.clone()),
                data_and_index.index as usize,
            );
            let id = id_in_database(&file, database);
            if id.is_some_and(|id| !others.contains(&id)) {
                return id;
            }
        }
        None
    }
}

fn font_to_fontdescriptor(font: &Font) -> FontDescriptor {
    let style = match font.style() {
        FontStyle::Normal => ServoFontStyle::normal(),
        FontStyle::Italic => ServoFontStyle::ITALIC,
        FontStyle::Oblique => ServoFontStyle::OBLIQUE,
    };

    let width = match font.stretch() {
        FontStretch::UltraCondensed => ServoFontWidth::ULTRA_CONDENSED,
        FontStretch::ExtraCondensed => ServoFontWidth::EXTRA_CONDENSED,
        FontStretch::Condensed => ServoFontWidth::CONDENSED,
        FontStretch::SemiCondensed => ServoFontWidth::SEMI_CONDENSED,
        FontStretch::Normal => ServoFontWidth::NORMAL,
        FontStretch::SemiExpanded => ServoFontWidth::SEMI_EXPANDED,
        FontStretch::Expanded => ServoFontWidth::EXPANDED,
        FontStretch::ExtraExpanded => ServoFontWidth::EXTRA_EXPANDED,
        FontStretch::UltraExpanded => ServoFontWidth::ULTRA_EXPANDED,
    };

    let variation_settings = font
        .variations()
        .iter()
        .map(|variation| FontVariation {
            tag: u32::from_be_bytes(variation.tag),
            value: variation.value,
        })
        .collect();

    FontDescriptor {
        weight: FontWeight::from_float(font.weight() as f32),
        width,
        style,
        variant: FontVariantCaps::Normal,
        pt_size: Au::from_px(16),
        variation_settings,
        synthesis_weight: FontSynthesis::Auto,
        optical_sizing: FontOpticalSizing::Auto,
    }
}

fn fallback_descriptor() -> FontDescriptor {
    FontDescriptor {
        weight: FontWeight::normal(),
        width: ServoFontWidth::hundred(),
        style: ServoFontStyle::normal(),
        variant: FontVariantCaps::Normal,
        pt_size: Au::from_px(16),
        variation_settings: vec![],
        synthesis_weight: FontSynthesis::Auto,
        optical_sizing: FontOpticalSizing::Auto,
    }
}

fn fontfamily_to_singlefontfamily(family: &FontFamily) -> SingleFontFamily {
    match family {
        FontFamily::Serif => SingleFontFamily::Generic(GenericFontFamily::Serif),
        FontFamily::SansSerif => SingleFontFamily::Generic(GenericFontFamily::SansSerif),
        FontFamily::Cursive => SingleFontFamily::Generic(GenericFontFamily::Cursive),
        FontFamily::Fantasy => SingleFontFamily::Generic(GenericFontFamily::Fantasy),
        FontFamily::Monospace => SingleFontFamily::Generic(GenericFontFamily::Monospace),
        FontFamily::Named(name) => SingleFontFamily::FamilyName(FamilyName {
            name: name.as_str().into(),
            syntax: FontFamilyNameSyntax::Quoted,
        }),
    }
}

impl FontResolver for SvgFontResolver {
    fn resolve(&self, font: &Font, database: &mut Arc<fontdb::Database>) -> Option<fontdb::ID> {
        self.insert_into_database(font, database)
    }

    fn resolve_fallback(
        &self,
        character: char,
        excluded: &[fontdb::ID],
        database: &mut Arc<fontdb::Database>,
    ) -> Option<fontdb::ID> {
        if let Some(id) = self.font_of_same_family(character, excluded, database) {
            return Some(id);
        }
        {
            let cache = self.fallback_cache.lock().unwrap();
            for file in cache.get(&character).into_iter().flatten() {
                if let Some(id) = id_in_database(file, database) &&
                    !excluded.contains(&id)
                {
                    return Some(id);
                }
            }
        }
        let fallback_options =
            FallbackFontSelectionOptions::new(character, None, Language::UNKNOWN);

        for family in fallback_font_families(fallback_options) {
            let family = FontFamilyDescriptor::new(
                SingleFontFamily::FamilyName(FamilyName {
                    name: family.into(),
                    syntax: FontFamilyNameSyntax::Quoted,
                }),
                FontSearchScope::Any,
            );
            let fallback_descriptor = fallback_descriptor();

            let font_templates = self
                .context
                .matching_templates(&fallback_descriptor, &family);

            for font_template in font_templates {
                let Some(font_ref) = self.context.font(font_template, &fallback_descriptor) else {
                    continue;
                };
                if !font_ref.has_glyph_for(character) {
                    continue;
                }

                let Ok(data_and_index) = font_ref.font_data_and_index() else {
                    continue;
                };

                let file: FontFile = (
                    Arc::new(data_and_index.data.clone()),
                    data_and_index.index as usize,
                );
                let Some(id) = id_in_database(&file, database) else {
                    continue;
                };
                if excluded.contains(&id) {
                    continue;
                }

                self.fallback_cache
                    .lock()
                    .unwrap()
                    .entry(character)
                    .or_default()
                    .push(file);
                return Some(id);
            }
        }
        None
    }
}
