# 0008. Baked-text repair pipeline

Status: Accepted; amended by [0013](0013-remove-lexical-order-evidence.md)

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
   order votes for it, with word edges counting as non-joining neighbours. A line where no
   pair votes has no order evidence and keeps its order (ADR 0013).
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

Joining-form evidence is sought only on lines that presentation forms show to be baked. Lines
without presentation forms are reordered only on the letter-order evidence of ADR 0015, when its
calibrated probability of visual order reaches 0.999, its positional cues agree and the repair
lays out as the line again; lines that mix a few presentation forms with base letters get
neither.

## Consequences

- Clean text is never changed by the joining-form path, which acts only on presentation
  forms. The letter-order path changed no clean line of the benchmark sets
  (`docs/benchmarks/plain-order-repair.md`). Repairs on the fixture corpus and generated round
  trips are exact for every case the evidence can decide.
- Lines of base letters stored in visual order are repaired when the language pack has a
  letter-order model and the line gives strong evidence (ADR 0015). Short lines stay as they are.
- Lines whose letters all take isolated forms, such as "أن لا" or a run of lam-alef ligatures,
  carry no joining evidence and keep their extracted order (ADR 0013). A line made only of
  single-glyph words reads the same in both orders.
- A word ligature typed on purpose inside a line that is otherwise baked is expanded with the
  rest of the line.
- A line that starts with Latin letters and ends with a baked run is ambiguous between a
  left-to-right paragraph and a right-to-left one; it is laid out right to left.
- Digit and Latin runs fused to neighbouring words by pypdf, and lam-alef ligatures transposed
  by pdftotext, remain unrepaired and are recorded as strict expected failures in the fixture
  tests.
- The thresholds are constants in the fixer, validated against the corpus and the property
  tests. Moving them into pack data is deferred until a second script needs different values.

## Known limitations

The document fixtures in `tests/fixtures/documents/` run real sentences through LibreOffice,
Chromium and reportlab, then through pypdf, pdfminer.six and pdftotext. Every line the repair
does not restore is a strict expected failure whose reason names one or more headings below.

### Combining mark separated from its letter

A damma or other mark is extracted before its letter, or, with pypdf on LibreOffice's PDF,
as a quotation mark that travels with its letter to the end of the line. Marks and the letters
carrying them are not moved, because the evidence for where they belong is the glyph position,
which plain text no longer carries.

### Punctuation or number moved in logical text

pypdf returns a line in logical order but moves the final full stop to the start or into a
number, or moves a number together with the words before it to the end of the line, adding a
leading space. The words themselves are correct, so nothing marks the line as damaged.

### Spaces moved around a number

pdftotext wraps a number inside right-to-left text in embedding controls and places the
neighbouring space on the wrong side of it.

### Spaces inserted inside words

Chromium's PDFs place glyph runs so that pdftotext emits a space inside many words. Removing
them requires a lexicon to decide which spaces are real.

### Glyphs without a Unicode mapping

Some glyphs in Chromium's PDFs have no Unicode mapping, so pypdf and pdfminer.six emit NUL
characters or wrong letters in their place. The text is lost and cannot be recovered.

### Diacritics removed before drawing

arabic-reshaper deletes harakat by default, so the PDF itself never contains the damma of
"تُعد". The repaired line is correct apart from the missing mark. Sahh's own pre-shaping keeps
harakat (ADR 0014); the loss happens in the producer and cannot be repaired.

### Marks after their letter in visual order

Producers that lay text out for engines without bidi, Sahh's own shape-and-reverse mode
included, place each mark after its letter in the visual stream so that the engine attaches it
to the right glyph. Reordering such a line puts the mark before its letter. Telling these marks
apart from marks reversed together with their letters needs the producer's convention, which the
text does not record.

### Base letters in visual order

pdfminer.six returns LibreOffice's text as base letters in visual order, without presentation
forms. The letter-order model of ADR 0015 restores whole sentences of the fixture corpus, but a
line with fewer than three distinct Arabic words cannot reach its threshold of 0.999 and is left
in visual order; between an eighth and a fifth of two- and three-word lines are restored, as the
benchmark in `docs/benchmarks/plain-order-repair.md` shows. The two-word fragment
`ةروتافلا يلامجإ` of the invoice line is one of them. A line in which no word starts with the
word-final letters ة or ى is never reordered, whatever its other evidence.

### Sentences split across lines

pdfminer.six breaks a sentence into several lines around an embedded number or a run of
glyphs, so no extracted line corresponds to one sentence.
