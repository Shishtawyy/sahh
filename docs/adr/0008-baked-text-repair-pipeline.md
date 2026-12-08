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

1. Per-line evidence: the presentation-form ratio from the script's data, and order evidence
   from Unicode joining forms. Each pair of adjacent forms that fits only one order votes for
   it, with word edges counting as non-joining neighbours. When no pair votes, arafix's
   lexical detector reads the line with presentation forms folded.
2. Reorder lines with an order score of at least 0.3 using python-bidi (UAX #9) at the
   script's paragraph direction.
3. Fold presentation forms in lines with a ratio of at least 0.3, one code point at a time
   with NFKC (UAX #15), after reordering so that ligatures such as lam-alef expand in logical
   order.
4. In every repaired line, swap the characters of a mirrored pair that is balanced but closes
   before it opens. python-bidi does not mirror characters, so pairs inverted by producers
   that do are restored here.

Lines with fewer than two script letters, or without evidence, are returned unchanged.

Poppler's pdftotext extracts lam-alef ligatures from Chromium PDFs as alef-lam in lines that
are otherwise in logical order. arafix reads that transposition as strong evidence of visual
order, so lines where arafix reports a certain lam-alef transposition get no lexical evidence.

## Consequences

- Repairs on the fixture corpus and on generated round trips are exact for every case that the
  evidence can decide. Lines whose words all shape to a single glyph read the same in both
  orders and are not reordered.
- Digit and Latin runs fused to neighbouring words by pypdf, and lam-alef ligatures transposed
  by pdftotext, remain unrepaired and are recorded as strict expected failures in the fixture
  tests.
- arafix is used only for detection, which limits exposure to its reordering behaviour. Its
  lexical evidence covers Arabic only; lines in other scripts rely on joining forms alone.
- The thresholds are constants in the fixer, validated against the corpus and the property
  tests. Moving them into pack data is deferred until a second script needs different values.
