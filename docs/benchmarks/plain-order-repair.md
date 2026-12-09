# Plain-order repair benchmark

This page measures the repair of Arabic lines whose base letters, without presentation forms,
arrive in visual order (ADR 0015). The shipped fixer of the Arabic pack runs on clean lines and
on their visual versions, so the numbers include every guard that decides whether a line is
changed: the calibrated probability of at least 0.999, the positional cues, and the round
trip of the result through a producer's layout. The tables are produced by
`tests/benchmarks/plain_order.py`, and a test fails if this page no longer matches them.

## Method

- **Changed** counts clean lines the fixer changes: false positives, correct text made wrong.
- **Visual** lines are the clean lines reordered for display with the Unicode Bidirectional
  Algorithm, the order a PDF generator draws them in and pdfminer.six returns them. Lines that
  reordering leaves unchanged are not counted.
- **Restored** counts visual lines the fixer turns back into exactly the clean line. **Wrong**
  counts visual lines it changes into anything else.
- **Recall** is restored over visual lines. **Precision** is restored over every line the fixer
  changes, clean or visual, with one visual line per clean line.
- Lines are grouped by their number of space-separated words.

No line of any set comes from the text the model was trained on, and no line appears in two
sets.

## Data

| Set | Source | Licence | Use |
|---|---|---|---|
| Held out | Arabic translations of Chromium, `chromium/chromium` at 40db13ad, messages without placeholders, less lines also in the development set | BSD 3-Clause | Acceptance |
| Confirmation | Arabic string resources of Android, `aosp-mirror/platform_frameworks_base` at 1cdfff55 and `aosp-mirror/platform_packages_apps_settings` at 7c598253, strings without placeholders, less lines of the other sets | Apache 2.0 | Acceptance, after the third change |
| Development | Arabic translations of Firefox, `mozilla-l10n/firefox-l10n` at ac949b42 | MPL 2.0 | Choosing the model parameters |
| Development | Arabic translations of Django, `django/django` at 772fe0ac | BSD 3-Clause | Choosing the model parameters |
| Development | Sentences of UD Arabic-PUD, `UniversalDependencies/UD_Arabic-PUD` at c606299b | CC BY-SA 3.0 | Choosing the model parameters |

The lines are extracted verbatim by `tools/benchmarks/build_clean_lines.py` from sources pinned by
SHA-256 digest; `tests/benchmarks/data/README.md` carries their licence notices. They include
short user-interface strings, Arabic mixed with Latin product names, markup and placeholders,
numbers and vocalised words.

## Scoring history

The held-out set was scored five times, each time with no false positive; it never chose a
parameter:

1. With the first model: 8,358 visual lines detected.
2. After each distinct word was made to count once, a change found by a property test: a name
   the model misreads, such as بيروت, repeated three times reached the threshold.
3. After a code review found clean lines of transliterated names, such as `دي بي إم دبليو`,
   reordered, and visual lines with markup repaired into other text. The fixer now requires the
   positional cues to point to visual order and keeps a repair only if its layout gives the line
   back; single letters no longer count as words; word-start n-grams keep their occurrence
   counts; repeated Bible verses are kept once. The benchmark then changed from scoring the
   detector to running the fixer, so wrong repairs are counted.
4. After a second review found two gaps. Words that end like the reversed article, such as
   بلا, فعلا and مثلا, supplied the positional cue in place of the article, so a line of them
   with transliterated names was reordered. Visual lines from producers that mirror brackets
   were no longer repaired, because the round trip compared them only with a layout without
   mirroring. The fixer now requires a word-final letter at the start of a word, and the round
   trip also accepts a layout with mirrored brackets when no layout without mirroring gives the
   line back. Held-out recall fell from 68.98 to 55.84 percent; development recall from 51.78
   to 39.97 percent.

The confirmation set was added after the third change and first scored with that model. Its
second scoring, after the fourth change, showed 10 more wrong repairs, all fragments of ICU
plural messages whose braces balance only across lines, accepted through the new mirrored
layout. The mirrored layout is now accepted only for lines whose brackets balance, and the
third scoring, like the fifth of the held-out set, gave the numbers below. This decision was
taken on the confirmation set; it can only block repairs, so it leaves the false-positive
counts unchanged.

## Held-out results

| Clean lines | Count |
|---|--:|
| lines | 11,719 |
| up to 3 words | 3,886 |
| with Latin letters | 2,910 |
| with digits | 374 |
| with harakat | 4,181 |

| Lines | Clean | Changed | False-positive rate | Visual | Restored | Wrong | Recall | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 1 word | 513 | 0 | 0.00 % | 513 | 0 | 0 | 0.00 % | n/a |
| 2-3 words | 3,373 | 0 | 0.00 % | 3,373 | 574 | 0 | 17.02 % | 100.00 % |
| 4-7 words | 4,295 | 0 | 0.00 % | 4,295 | 2,722 | 1 | 63.38 % | 99.96 % |
| 8+ words | 3,538 | 0 | 0.00 % | 3,538 | 3,248 | 6 | 91.80 % | 99.82 % |
| All lines | 11,719 | 0 | 0.00 % | 11,719 | 6,544 | 7 | 55.84 % | 99.89 % |

## Confirmation results

| Clean lines | Count |
|---|--:|
| lines | 6,269 |
| up to 3 words | 2,089 |
| with Latin letters | 980 |
| with digits | 265 |
| with harakat | 2,088 |

| Lines | Clean | Changed | False-positive rate | Visual | Restored | Wrong | Recall | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 1 word | 207 | 0 | 0.00 % | 207 | 0 | 0 | 0.00 % | n/a |
| 2-3 words | 1,882 | 0 | 0.00 % | 1,882 | 386 | 0 | 20.51 % | 100.00 % |
| 4-7 words | 2,423 | 0 | 0.00 % | 2,423 | 1,602 | 0 | 66.12 % | 100.00 % |
| 8+ words | 1,757 | 0 | 0.00 % | 1,757 | 1,509 | 5 | 85.89 % | 99.67 % |
| All lines | 6,269 | 0 | 0.00 % | 6,269 | 3,497 | 5 | 55.78 % | 99.86 % |

No clean line of either set is changed. Over the 17,988 lines of both, the false-positive rate is
below 0.017 percent at 95 percent confidence (rule of three), within the acceptance limit of 0.1
percent.

The wrong repairs are lines whose visual version is also the layout of a different logical
line under the other paragraph direction, which base letters cannot reveal. All but one are
lines of HTML or ICU markup, often opened by a right-to-left mark, such as
`<p>سيظهر هذا الخطأ … Windows.</p>`. The other is a held-out sentence whose translation writes
`1.1 TLS` where the repair gives `TLS 1.1`; both lay out to the same visual line. In the
development set, placeholders such as `{ $amount }` and `%s` do the same.

Clean lines with balanced brackets also pass the round trip through a layout with mirrored
brackets once read reversed, so for them only the probability and the positional cues guard
against a change. The tables above count them among the clean lines.

## Development results

| Clean lines | Count |
|---|--:|
| lines | 11,012 |
| up to 3 words | 4,578 |
| with Latin letters | 2,919 |
| with digits | 516 |
| with harakat | 4,362 |

| Lines | Clean | Changed | False-positive rate | Visual | Restored | Wrong | Recall | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|--:|
| 1 word | 1,499 | 0 | 0.00 % | 1,463 | 0 | 0 | 0.00 % | n/a |
| 2-3 words | 3,079 | 0 | 0.00 % | 3,078 | 413 | 0 | 13.42 % | 100.00 % |
| 4-7 words | 3,091 | 0 | 0.00 % | 3,090 | 1,378 | 5 | 44.60 % | 99.64 % |
| 8+ words | 3,343 | 0 | 0.00 % | 3,342 | 2,595 | 19 | 77.65 % | 99.27 % |
| All lines | 11,012 | 0 | 0.00 % | 10,973 | 4,386 | 24 | 39.97 % | 99.46 % |

The visual lines of these tables are laid out without mirroring. Producers that mirror
brackets are covered by property tests and, on the development set, by one further count: of the
2,369 lines with brackets that a mirrored layout changes, 662 are restored and 74 repaired
wrongly. Every wrong repair holds markup or placeholders, such as `{ -vendor-short-name }`.

## Lines extracted in visual order

The five Arabic lines of the LibreOffice fixture as pdfminer.six extracts them
(`tests/fixtures/documents/libreoffice-amiri__pdfminer.txt`) were also used during development.

| Lines extracted in visual order | Changed | Equal to a source sentence |
|--:|--:|--:|
| 5 | 4 | 2 |


The notice and the contract clause come out exactly as written. The lecture-notes line is
reordered but keeps its damma, extracted as a separate apostrophe, apart from its letter. The
invoice line is split across lines by the extractor: its longer fragment is reordered, and its
two-word fragment `ةروتافلا يلامجإ` is left as extracted.

## Reading the numbers

- Single words are never changed: one word cannot carry enough evidence.
- A line needs at least three distinct Arabic words of two letters or more to reach the
  threshold; fewer cannot, whatever their letters. Every repaired line of the 2-3 word group
  has at least three such words.
- Lines of four words or more are restored in most cases.
- A line is changed only if the word-final letters ة and ى start more of its words than they
  end, which clean Arabic words do not do. Lines without such a word, such as lists of names,
  alone or beside words that end like the reversed article, are never changed, however
  strongly their letters read reversed.
- A fifth of the held-out and confirmation visual lines of four words or more, and nearly a
  third of the development ones, lack that cue and are left unchanged; this costs recall, not
  precision.
- The model file `src/sahh/packs/languages/ar/letter-order.toml` holds 9,435 n-grams and 2,913
  backoff weights in 211 KB (53 KB compressed).

## Reproducing

```bash
uv run python -m tests.benchmarks.plain_order held-out
```

```bash
uv run python -m tests.benchmarks.plain_order confirmation
```

```bash
uv run python -m tests.benchmarks.plain_order development
```

```bash
uv run python -m tests.benchmarks.plain_order real
```
