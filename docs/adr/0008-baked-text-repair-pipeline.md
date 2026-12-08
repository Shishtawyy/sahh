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

Compose the repair from narrow, well-defined steps:

1. Per-line evidence: presentation-form ratio from the script's data, and order evidence from
   Unicode joining forms, with arafix's detector as the fallback when a line has no
   presentation forms.
2. Reorder visual lines with python-bidi (UAX #9) at right-to-left paragraph level, then swap
   mirrored pairs that end up inverted.
3. Fold presentation forms one code point at a time with NFKC (UAX #15), after reordering so
   ligature decompositions such as lam-alef come out in logical order.

## Consequences

- Repairs on the fixture corpus and on generated round trips are exact for every case that the
  evidence can decide; undecidable cases are left unchanged.
- Word-order-only reversal with logical letters (pypdf on some PDFs) and digit runs fused to
  words by the extractor remain unrepaired and are recorded as strict expected failures.
- arafix is used only for detection, which limits exposure to its reordering behaviour.
