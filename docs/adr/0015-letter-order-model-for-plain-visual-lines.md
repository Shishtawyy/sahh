# 0015. Letter-order model for plain lines in visual order

Status: Accepted

## Context

Some producers and extractors deliver Arabic base letters, without presentation forms, in visual
order. pdfminer.six returns LibreOffice's PDFs this way: `.عرفلا ىلإ هجوتلا دنع` for
`عند التوجه إلى الفرع.`. The baked-text pipeline (ADR 0008) reads order only from joining forms, so
these lines carry no evidence it can use and are left unchanged, listed as the known limitation
"Base letters in visual order".

Such a line differs from clean text only in its letter order, and clean text is far more common
than damaged text. Changing a clean line is worse than leaving a damaged one, so the evidence must
be strong, its confidence calibrated, and the detector measured on clean text it was not built
from before it is allowed to change anything.

## Decision

Score the order of a plain line with a character n-gram model of Arabic words, and reorder the line
only when the calibrated probability that it is visual reaches 0.999.

- **Model.** Character 4-grams over words padded with three leading boundaries and one trailing
  boundary, estimated with interpolated Kneser-Ney (discount 0.75). N-grams of order 3 and 4 seen
  fewer than 100 times are pruned, and backoff weights are recomputed so that each context still
  sums to one (ARPA backoff). Log probabilities are stored in base 10 to two decimals.
- **Normalisation.** Nonspacing marks and tatweel are ignored, and alef with hamza or madda and
  alef wasla fold to alef, since spelling of hamza varies between sources. Words are maximal runs
  of letters the model knows. A line holding a letter of the script that the model does not know,
  such as Persian keheh or the veh of loanwords, gives no evidence.
- **Evidence.** For each distinct word of two letters or more, the log-likelihood ratio of the
  word read reversed against read forward, clipped to three nats so that one rare word cannot
  decide a line; letters that occur only word-finally (ة, ى) found at the start of a word; the
  article ال at the start of a word against its reversal لا at the end. A repeated word counts
  once, since it is no independent evidence.
- **Confidence.** A logistic regression on the three sums, fitted on held-out pairs of lines and
  their visual versions, gives the probability that the line is visual. It is reported through
  `Detection` like other evidence. The fixer reorders only at 0.999 and above, a threshold fixed
  before the held-out benchmark was run.
- **Scope.** Only lines without presentation forms use this model; lines with presentation forms
  keep the joining-form evidence of ADR 0008. The model is a strategy behind the existing
  `OrderDetector` protocol, and its data is the `letter_order` capability of a language pack, so
  the core stays language-free.
- **Data.** The table is built offline by `tools/letter_order/build_letter_order.py` from two
  sources pinned by commit and SHA-256 digest, both dedicated to the public domain under CC0 1.0:
  the Arabic Bible of the bible-corpus project (Smith and Van Dyck translation), and the Arabic
  sentences of Mozilla Common Voice, whose README states that the sentence text in `server/data`
  is released under CC0. CC0 waives copyright and related rights, so statistics derived from these
  texts may be redistributed without conditions; sources are credited all the same.
- **Acceptance.** The detector is wired into repair only if its false-positive rate on at least
  10,000 clean lines from sources other than the training text is at or below 0.1 percent at the
  shipped threshold. The benchmark in `tests/benchmarks/` keeps a development set, used to choose
  the parameters above, apart from a held-out set scored once, and a test fails if the held-out
  rate rises above the limit.

## Consequences

- Lines of base letters in visual order are repaired when they are long enough to give strong
  evidence. Lines of one word never reach the threshold, and most two- and three-word lines stay
  below it: precision is chosen over recall.
- The Arabic pack grows by the model file. Persian and Urdu packs need their own models before
  their plain lines are repaired.
- Text whose letter statistics differ from the training text, such as transliterated foreign
  names, is the main source of false positives; the benchmark reports them by line length.
- Retraining means updating the pinned sources and regenerating the table and the benchmark.
