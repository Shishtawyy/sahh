# 0013. Remove lexical order evidence and arafix

Status: Accepted

## Context

ADR 0008 used arafix as a fallback order detector: when no pair of joining forms voted on a
line, arafix's lexical evidence decided whether the line was reversed. Its evidence was already
restricted to lines with presentation forms because it scores common clean phrases, such as
greetings, as reversed with full confidence, and it was disabled on lines with transposed
lam-alef ligatures. arafix is a runtime dependency used for this one fallback, and its order
detection is unreliable on short phrases, which are the lines that reach the fallback.

Removing the fallback changes no result in the fixture corpora: every baked line in
`tests/fixtures/baked/` and `tests/fixtures/documents/` carries joining evidence.

## Decision

Remove the `LexicalOrder` detector, the `lexical_order` pack capability and the arafix
dependency. Joining forms are the only order evidence, and `BakedRepairFixer` takes one order
detector behind the `OrderDetector` protocol.

## Consequences

- One runtime dependency fewer, and no lexicon whose coverage pack authors must judge.
- Known limitation: a baked line whose letters all take isolated forms, such as "أن أن" or a
  run of lam-alef ligatures, has no order evidence and is folded in its extracted order. A
  strict expected failure in `tests/fixers/test_baked_repair_fixer.py` records it. Lines made
  only of single-glyph words read the same in both orders, so the visible damage is limited to
  word order.
- A pack that still declares `lexical_order` keeps loading: no fixer requires the capability,
  and capabilities no fixer requires are ignored.
