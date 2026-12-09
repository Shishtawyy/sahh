# Plain-order repair benchmark

This page measures the repair of Arabic lines whose base letters, without presentation forms,
arrive in visual order (ADR 0015). The shipped fixer of the Arabic pack runs on clean lines and
on their visual versions, so the numbers include every guard that decides whether a line is
changed: the calibrated probability of at least 0.999, the positional cues, and the round trip
of the result. The tables are produced by `tests/benchmarks/plain_order.py`, and a test fails if
this page no longer matches them.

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
| Confirmation | Arabic string resources of Android, `aosp-mirror/platform_frameworks_base` at 1cdfff55 and `aosp-mirror/platform_packages_apps_settings` at 7c598253, strings without placeholders, less lines of the other sets | Apache 2.0 | Scored once, with the final model |
| Development | Arabic translations of Firefox, `mozilla-l10n/firefox-l10n` at ac949b42 | MPL 2.0 | Choosing the model parameters |
| Development | Arabic translations of Django, `django/django` at 772fe0ac | BSD 3-Clause | Choosing the model parameters |
| Development | Sentences of UD Arabic-PUD, `UniversalDependencies/UD_Arabic-PUD` at c606299b | CC BY-SA 3.0 | Choosing the model parameters |

The lines are extracted verbatim by `tools/benchmarks/build_clean_lines.py` from sources pinned by
SHA-256 digest; `tests/benchmarks/data/README.md` carries their licence notices. They include
short user-interface strings, Arabic mixed with Latin product names, markup and placeholders,
numbers and vocalised words.

## Scoring history

The held-out set was scored three times, each time with no false positive; it never chose a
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

The confirmation set was added after the third change and scored once, with the final model.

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
| 2-3 words | 3,373 | 0 | 0.00 % | 3,373 | 959 | 0 | 28.43 % | 100.00 % |
| 4-7 words | 4,295 | 0 | 0.00 % | 4,295 | 3,636 | 1 | 84.66 % | 99.97 % |
| 8+ words | 3,538 | 0 | 0.00 % | 3,538 | 3,489 | 7 | 98.62 % | 99.80 % |
| All lines | 11,719 | 0 | 0.00 % | 11,719 | 8,084 | 8 | 68.98 % | 99.90 % |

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
| 2-3 words | 1,882 | 0 | 0.00 % | 1,882 | 600 | 0 | 31.88 % | 100.00 % |
| 4-7 words | 2,423 | 0 | 0.00 % | 2,423 | 2,066 | 0 | 85.27 % | 100.00 % |
| 8+ words | 1,757 | 0 | 0.00 % | 1,757 | 1,623 | 5 | 92.37 % | 99.69 % |
| All lines | 6,269 | 0 | 0.00 % | 6,269 | 4,289 | 5 | 68.42 % | 99.88 % |

No clean line of either set is changed. Over the 17,988 lines of both, the false-positive rate is
below 0.017 percent at 95 percent confidence (rule of three), within the acceptance limit of 0.1
percent.

The wrong repairs are lines of HTML or ICU markup, often opened by a right-to-left mark, such as
`<p>سيظهر هذا الخطأ … Windows.</p>`. Their visual versions read as a different logical line under
the other paragraph direction, and the direction of such a line cannot be recovered from base
letters.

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
| 2-3 words | 3,079 | 0 | 0.00 % | 3,078 | 735 | 0 | 23.88 % | 100.00 % |
| 4-7 words | 3,091 | 0 | 0.00 % | 3,090 | 1,986 | 6 | 64.27 % | 99.70 % |
| 8+ words | 3,343 | 0 | 0.00 % | 3,342 | 2,961 | 21 | 88.60 % | 99.30 % |
| All lines | 11,012 | 0 | 0.00 % | 10,973 | 5,682 | 27 | 51.78 % | 99.53 % |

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
  threshold; fewer cannot, whatever their letters. The repaired two- and three-word lines are
  those with three such words.
- Lines of four words or more are restored in most cases.
- Clean lines without the article or a word-final letter, such as lists of names, are never
  changed, however strongly their letters read reversed.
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
