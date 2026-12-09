# 0014. In-house shaper driven by UCD data in packs

Status: Accepted

## Context

Pre-shaping used arabic-reshaper, a runtime dependency with its own letter tables. Sahh needs
only a small part of it, the contextual forms and the lam-alef ligatures, and it had to work
around its behaviour: marks before the first letter were dropped when marks were shifted for
visual order, and harakat are deleted unless configured otherwise. Its tables also sit outside
the language packs, so the pack capability `preshape` meant "arabic-reshaper knows these
letters", which pack authors could not check.

## Decision

Shape with a small shaper in `sahh.fixers.preshape.shaper`, driven by data in the packs:

- **Data.** `tools/unicode/build_shaping_data.py` derives each script's joining types,
  presentation forms and lam-alef ligatures from ArabicShaping.txt and UnicodeData.txt of
  Unicode 17.0.0, whose SHA-256 digests it pins, and writes `shaping/arab.toml`. The core holds
  only the language-free `ShapingTable` model; packs declaring `preshape` must provide data.
- **Joining.** The rules of the Unicode Standard, chapter 9: joining types R, D, C, T and U,
  transparent characters skipped when finding neighbours, ZWJ and tatweel joining both sides,
  ZWNJ breaking the join, and lam followed by alef forming the ligature.
- **Missing forms.** A letter joins only on the sides Unicode encodes forms for, since the
  receiving application shows its base character in isolated shape. Noon ghunna (U+06BA) has no
  initial or medial form and joins only the preceding letter; letters without any presentation
  form, such as most of Arabic Supplement, join neither neighbour.
- **Invariant.** The output keeps logical order, every mark and every character without a form,
  so NFKC folds it back to the input when the input is in NFKC. Property tests check this.
- **Marks in visual order.** Before shape-and-reverse output is reversed, the nonspacing marks
  of each right-to-left letter are moved before it in reverse order, so that after the reversal
  the letter is followed by its marks in logical order (UAX #9, L3). Format controls such as
  isolates, LRM, ALM and ZWJ, and marks on left-to-right letters, keep their places.

Intentional differences from arabic-reshaper, each with a test in
`tests/fixers/test_shaper_differential.py`; on a generated corpus of 5,000 words the outputs are
otherwise identical:

- Harakat are kept. arabic-reshaper deletes them by default.
- The Allah word ligature (U+FDF2) is not formed; fonts often lack it, and people type it on
  purpose (ADR 0008).
- ZWJ is kept, and marks that follow it stay in place. arabic-reshaper removes ZWJ and moves
  those marks onto the next letter.
- Lam and alef separated by a mark do not ligate. A ligature would put the mark after the alef,
  which breaks the NFKC invariant.

## Consequences

- Runtime dependencies are python-bidi only. arabic-reshaper remains a development dependency,
  as the reference of the differential tests and in the reportlab fixture path, and an import
  contract keeps it out of the package.
- Supporting a new shaped script means generating its data, not waiting for a library.
- The expected failure on the lecture-notes line in the document fixtures remains: the PDF was
  produced with arabic-reshaper's defaults, which deleted the damma before the page was drawn.
  Sahh's own pre-shaping keeps it, and a corpus test shows the sentence surviving pre-shaping and
  repair intact.
- Moving to a new Unicode version means updating the pin and digests and regenerating.
