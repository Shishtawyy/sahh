# Plain-order detection benchmark

This page measures the letter-order detector that decides whether an Arabic line of base letters,
without presentation forms, arrived in visual order (ADR 0015). Repair acts on a line only when
the detector's probability reaches the shipped threshold of 0.999, so the numbers below are
measured at that threshold. The tables are produced by `tests/benchmarks/plain_order.py`, and a
test fails if this page no longer matches them.

## Method

- **Clean lines** are scored as they are. A clean line the detector flags is a false positive:
  repair would have changed correct text.
- **Visual lines** are the same lines reordered for display with the Unicode Bidirectional
  Algorithm, the order a PDF generator draws them in and pdfminer.six returns them. A visual line
  the detector flags is a detection. Lines that reordering leaves unchanged are not counted.
- **Extracted in visual order** are the five Arabic lines of the LibreOffice fixture as pdfminer.six
  extracts them (`tests/fixtures/documents/libreoffice-amiri__pdfminer.txt`). They have no
  clean counterpart in the table.
- Lines are grouped by their number of space-separated words. Precision is computed over the
  clean lines and their visual versions together, one visual line per clean line.

No line of either set comes from the text the model was trained on.

## Data

| Set | Source | Licence | Use |
|---|---|---|---|
| Held out | Arabic translations of Chromium, `chromium/chromium` at 40db13ad, messages without placeholders, less lines also in the development set | BSD 3-Clause | Scored once, after the model and threshold were fixed |
| Development | Arabic translations of Firefox, `mozilla-l10n/firefox-l10n` at ac949b42 | MPL 2.0 | Choosing the model parameters |
| Development | Arabic translations of Django, `django/django` at 772fe0ac | BSD 3-Clause | Choosing the model parameters |
| Development | Sentences of UD Arabic-PUD, `UniversalDependencies/UD_Arabic-PUD` at c606299b | CC BY-SA 3.0 | Choosing the model parameters |

The lines are extracted verbatim by `tools/benchmarks/build_clean_lines.py` from sources pinned by
SHA-256 digest; `tests/benchmarks/data/README.md` carries their licence notices. They include
short user-interface strings, Arabic mixed with Latin product names and placeholders, numbers and
vocalised words.

## Held-out results

| Clean lines | Count |
|---|--:|
| lines | 11,719 |
| up to 3 words | 3,886 |
| with Latin letters | 2,910 |
| with digits | 374 |
| with harakat | 4,181 |

| Lines | Clean | False positives | False-positive rate | Visual | Detected | Recall | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|
| 1 word | 513 | 0 | 0.00 % | 513 | 0 | 0.00 % | n/a |
| 2-3 words | 3,373 | 0 | 0.00 % | 3,373 | 1,027 | 30.45 % | 100.00 % |
| 4-7 words | 4,295 | 0 | 0.00 % | 4,295 | 3,795 | 88.36 % | 100.00 % |
| 8+ words | 3,538 | 0 | 0.00 % | 3,538 | 3,533 | 99.86 % | 100.00 % |
| All lines | 11,719 | 0 | 0.00 % | 11,719 | 8,355 | 71.29 % | 100.00 % |
| Extracted in visual order | 0 | 0 | n/a | 5 | 4 | 80.00 % | 100.00 % |

No held-out clean line is flagged. With zero false positives in 11,719 lines, the false-positive
rate is below 0.026 percent at 95 percent confidence (rule of three), within the acceptance limit
of 0.1 percent. Of the lines extracted in visual order, the one not detected is the two-word
fragment `ةروتافلا يلامجإ`, at probability 0.998.

The held-out set was scored twice. The first run, with no false positive and 8,358 detections,
preceded a change found by a property test, not by the benchmark: a name the model misreads, such
as بيروت, repeated three times reached the threshold, so each distinct word of a line now counts
once. The table shows the second run, after the calibration was refitted.

## Development results

| Clean lines | Count |
|---|--:|
| lines | 11,012 |
| up to 3 words | 4,578 |
| with Latin letters | 2,919 |
| with digits | 516 |
| with harakat | 4,362 |

| Lines | Clean | False positives | False-positive rate | Visual | Detected | Recall | Precision |
|---|--:|--:|--:|--:|--:|--:|--:|
| 1 word | 1,499 | 0 | 0.00 % | 1,463 | 1 | 0.07 % | 100.00 % |
| 2-3 words | 3,079 | 1 | 0.03 % | 3,078 | 836 | 27.16 % | 99.88 % |
| 4-7 words | 3,091 | 0 | 0.00 % | 3,090 | 2,258 | 73.07 % | 100.00 % |
| 8+ words | 3,343 | 0 | 0.00 % | 3,342 | 3,225 | 96.50 % | 100.00 % |
| All lines | 11,012 | 1 | 0.01 % | 10,973 | 6,320 | 57.60 % | 99.98 % |
| Extracted in visual order | 0 | 0 | n/a | 5 | 4 | 80.00 % | 100.00 % |

The one development false positive is `ريو دي جانيرو`, the transliterated name Rio de Janeiro,
at probability 0.9996: foreign names have letter statistics unlike Arabic words.

## Reading the numbers

- Single words are not flagged: one word cannot carry enough evidence. The one detection among
  development lines of one space-separated word is `نعم,لا,ربما`, three words joined by commas.
- Two- and three-word lines are flagged only when their evidence is strong, so most stay as they
  are. Lines of four words or more are detected in most cases.
- The model file `src/sahh/packs/languages/ar/letter-order.toml` holds 9,467 n-grams and 2,925
  backoff weights in 212 KB (53 KB compressed).

## Reproducing

```bash
uv run python -m tests.benchmarks.plain_order
```

```bash
uv run python -m tests.benchmarks.plain_order --development
```
