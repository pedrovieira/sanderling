/* This Source Code Form is subject to the terms of the Mozilla Public
 * License, v. 2.0. If a copy of the MPL was not distributed with this
 * file, You can obtain one at https://mozilla.org/MPL/2.0/. */

use std::ops::Range;

use icu_segmenter::LineSegmenter;
use icu_segmenter::options::{LineBreakOptions, LineBreakStrictness, LineBreakWordOption};
use smallvec::SmallVec;
use servo_base::text::Utf8CodeUnits;

pub(crate) struct LineBreaker {
    linebreaks: SmallVec<[Utf8CodeUnits; 8]>,
    current_linebreak_offset: usize,
    /// Whether or not the line breaker should include a break at this starting index.
    additional_break_at_start: Option<Utf8CodeUnits>,
}

impl LineBreaker {
    pub(crate) fn new(string: &str, options: LineBreakOptions<'_>) -> Self {
        // UAX #14 keeps adjacent Latin letters and digits together. With no other
        // characters the only break is at the end, unless CSS allows intra-word breaks.
        let linebreaks = if string.is_empty() {
            SmallVec::new()
        } else if options.strictness != Some(LineBreakStrictness::Anywhere) &&
            matches!(options.word_option, None | Some(LineBreakWordOption::Normal)) &&
            string.bytes().all(|b| b.is_ascii_alphanumeric())
        {
            smallvec::smallvec![Utf8CodeUnits(string.len() as u32)]
        } else if string.is_ascii() {
            // ASCII has neither complex-script dictionary boundaries nor multibyte
            // UTF-8 characters. Use the same ICU rules with byte offsets directly.
            LineSegmenter::new_for_non_complex_scripts(options)
                .segment_latin1(string.as_bytes())
                .skip(1)
                .map(|offset| Utf8CodeUnits(offset as u32))
                .collect()
        } else {
            LineSegmenter::new_auto(options)
                .segment_str(string)
                .skip(1)
                .map(|offset| Utf8CodeUnits(offset as u32))
                .collect()
        };
        Self {
            linebreaks,
            current_linebreak_offset: 0,
            additional_break_at_start: None,
        }
    }

    pub(crate) fn advance_to_linebreaks_in_range(
        &mut self,
        text_range: Range<Utf8CodeUnits>,
    ) -> &[Utf8CodeUnits] {
        let linebreaks_in_range = self.linebreaks_in_range_after_current_offset(text_range);
        self.current_linebreak_offset = linebreaks_in_range.end;
        &self.linebreaks[linebreaks_in_range]
    }

    fn linebreaks_in_range_after_current_offset(
        &self,
        text_range: Range<Utf8CodeUnits>,
    ) -> Range<usize> {
        assert!(text_range.start <= text_range.end);

        let mut linebreaks_range = self.current_linebreak_offset..self.linebreaks.len();

        while self.linebreaks[linebreaks_range.start] < text_range.start &&
            linebreaks_range.len() > 1
        {
            linebreaks_range.start += 1;
        }

        let mut ending_linebreak_index = linebreaks_range.start;
        while self.linebreaks[ending_linebreak_index] < text_range.end &&
            ending_linebreak_index < self.linebreaks.len() - 1
        {
            ending_linebreak_index += 1;
        }
        linebreaks_range.end = ending_linebreak_index;
        linebreaks_range
    }

    pub(crate) fn set_additional_break_at_start(&mut self, index: Utf8CodeUnits) {
        debug_assert!(self.additional_break_at_start.is_none());
        self.additional_break_at_start = Some(index);
    }

    pub(crate) fn take_additional_break_at_start(&mut self) -> Option<Utf8CodeUnits> {
        self.additional_break_at_start.take()
    }
}

#[cfg(test)]
mod test {
    use super::*;

    fn linebreaks_in_range_after_current_offset(
        linebreaker: &LineBreaker,
        range: Range<u32>,
    ) -> Range<usize> {
        linebreaker.linebreaks_in_range_after_current_offset(
            Utf8CodeUnits(range.start)..Utf8CodeUnits(range.end),
        )
    }

    #[test]
    fn test_linebreaker_ranges() {
        let linebreaker = LineBreaker::new("abc def", LineBreakOptions::default());
        assert_eq!(linebreaker.linebreaks.as_slice(), [Utf8CodeUnits(4), Utf8CodeUnits(7)]);
        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 0..5),
            0..1
        );
        // The last linebreak should not be included for the text range we are interested in.
        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 0..7),
            0..1
        );

        let linebreaker = LineBreaker::new("abc d def", LineBreakOptions::default());
        assert_eq!(
            linebreaker.linebreaks.as_slice(),
            [Utf8CodeUnits(4), Utf8CodeUnits(6), Utf8CodeUnits(9)]
        );
        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 0..5),
            0..1
        );
        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 0..7),
            0..2
        );
        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 0..9),
            0..2
        );

        assert_eq!(
            linebreaks_in_range_after_current_offset(&linebreaker, 4..9),
            0..2
        );

        std::panic::catch_unwind(|| {
            let linebreaker = LineBreaker::new("abc def", LineBreakOptions::default());
            linebreaks_in_range_after_current_offset(&linebreaker, 5..2);
        })
        .expect_err("Reversed range should cause an assertion failure.");
    }

    fn advance_to_linebreaks_in_range(
        linebreaker: &mut LineBreaker,
        range: Range<u32>,
    ) -> &[Utf8CodeUnits] {
        linebreaker
            .advance_to_linebreaks_in_range(Utf8CodeUnits(range.start)..Utf8CodeUnits(range.end))
    }

    #[test]
    fn test_linebreaker_stateful_advance() {
        let mut linebreaker = LineBreaker::new("abc d def", LineBreakOptions::default());
        assert_eq!(
            linebreaker.linebreaks.as_slice(),
            [Utf8CodeUnits(4), Utf8CodeUnits(6), Utf8CodeUnits(9)]
        );
        assert!(
            advance_to_linebreaks_in_range(&mut linebreaker, 0..7) ==
                &[Utf8CodeUnits(4), Utf8CodeUnits(6)]
        );
        assert!(advance_to_linebreaks_in_range(&mut linebreaker, 8..9).is_empty());

        // We've already advanced, so a range from the beginning shouldn't affect things.
        assert!(advance_to_linebreaks_in_range(&mut linebreaker, 0..9).is_empty());

        linebreaker.current_linebreak_offset = 0;

        // Sending a value out of range shouldn't break things.
        assert!(
            advance_to_linebreaks_in_range(&mut linebreaker, 0..999) ==
                &[Utf8CodeUnits(4), Utf8CodeUnits(6)]
        );

        linebreaker.current_linebreak_offset = 0;

        std::panic::catch_unwind(|| {
            let mut linebreaker = LineBreaker::new("abc d def", LineBreakOptions::default());
            advance_to_linebreaks_in_range(&mut linebreaker, 2..0);
        })
        .expect_err("Reversed range should cause an assertion failure.");
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ascii_breaks_match_icu() {
        for strictness in [
            LineBreakStrictness::Normal,
            LineBreakStrictness::Loose,
            LineBreakStrictness::Strict,
            LineBreakStrictness::Anywhere,
        ] {
            for word_option in [LineBreakWordOption::Normal, LineBreakWordOption::BreakAll] {
                let mut options = LineBreakOptions::default();
                options.strictness = Some(strictness);
                options.word_option = Some(word_option);
                let reference = LineSegmenter::new_auto(options);
                let compare = |text: &str| {
                    let actual = LineBreaker::new(text, options);
                    let expected: Vec<_> = reference.segment_str(text).skip(1).collect();
                    let offsets: Vec<_> = actual.linebreaks.iter().map(|offset| offset.0 as usize).collect();
                    assert_eq!(offsets, expected, "{text:?}");
                };

                compare("");
                for left in 0..=127u8 {
                    for right in 0..=127u8 {
                        let bytes = [left, right];
                        compare(std::str::from_utf8(&bytes).unwrap());
                    }
                }
                for text in [
                    "a123Az09", "1,200.00", "A-B C", " abc  def ", "a\r\nb",
                    "a\u{00a0}b", "a\u{0301}b", "א12a", "日本語abc", "ภาษาไทย",
                ] {
                    compare(text);
                }
            }
        }
    }
}
