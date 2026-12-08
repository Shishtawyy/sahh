# 0008. Baked-text repair pipeline

Status: Accepted

## Context

Two libraries repair baked Arabic text: arafix and arabic-repair. Both were evaluated against
text extracted from real PDFs (generated with reportlab and with Chromium, extracted with
pypdf, pdfminer.six and pdftotext) and against round trips of the shaping pipeline:

- arabic-repair reverses any line containing presentation forms, which corrupts shaped text
  that is already in logical order, and it collapses line breaks.
- arafix detects visual order from linguistic evidence and handles logical-order shaped text,
  but its reordering mishandles mirrored brackets and digit runs such as `10:30`, and its order
  detection is unreliable on short phrases.

## Decision

Compose the repair from narrow, well-defined steps, applied to each line independently:

1. Presentation-form evidence: the share of the script's letters that lie in its
   presentation-form ranges. Only lines where it reaches 0.3 are repaired. Word ligatures,
   such as U+FDF2 for "Allah", are left out of the count: arabic-reshaper emits U+FDF2, but
   people also type these forms on purpose.
2. Order evidence, only on those lines: each pair of adjacent joining forms that fits only one
   order votes for it, with word edges counting as non-joining neighbours. When no pair votes,
   and the pack declares the `lexical_order` capability, arafix's lexical detector reads the
   line with presentation forms folded.
3. Reorder lines with an order score of at least 0.3 using python-bidi (UAX #9). A line with
   left-to-right letters at both ends is laid out as a left-to-right paragraph; any other line
   uses the script's direction.
4. Fold presentation-form letters one code point at a time with NFKC (UAX #15), after
   reordering so that ligatures such as lam-alef expand in logical order. Symbols among the
   presentation forms, such as the rial sign, are kept.
5. Swap the characters of a paired bracket that is balanced but closes before it opens.
   python-bidi does not mirror characters, so pairs inverted by producers that do are
   restored here. Packs list only UAX #9 paired brackets; `<`, `>` and guillemets also act as
   operators and quotation marks.

Lines end at CRLF and at every character of bidi class B (UAX #9, rule P1), such as LF,
CR and U+2029, because the reordering treats each of them as the end of a paragraph.

arafix scores common clean phrases, such as greetings, as reversed with full confidence, so
its evidence never applies to lines without presentation forms. Poppler's pdftotext extracts
lam-alef ligatures from Chromium PDFs as alef-lam in lines that are otherwise in logical order,
which arafix also reads as visual order, so lines where arafix reports a certain lam-alef
transposition get no lexical evidence.

## Consequences

- Clean text is never changed, and repairs on the fixture corpus and generated round trips
  are exact for every case the evidence can decide.
- Lines of base letters stored in visual order are not repaired. A reliable order signal for
  them is future work.
- Lines whose letters all take isolated forms, such as "أن لا" or a run of lam-alef ligatures,
  carry no joining evidence. They are reordered only when the lexical detector finds evidence,
  and a line made only of single-glyph words reads the same in both orders.
- A word ligature typed on purpose inside a line that is otherwise baked is expanded with the
  rest of the line.
- A line that starts with Latin letters and ends with a baked run is ambiguous between a
  left-to-right paragraph and a right-to-left one; it is laid out right to left.
- Digit and Latin runs fused to neighbouring words by pypdf, and lam-alef ligatures transposed
  by pdftotext, remain unrepaired and are recorded as strict expected failures in the fixture
  tests.
- arafix is used only for detection, which limits exposure to its reordering behaviour. Its
  lexicon covers Arabic, so only packs whose language it covers declare `lexical_order`.
- The thresholds are constants in the fixer, validated against the corpus and the property
  tests. Moving them into pack data is deferred until a second script needs different values.
