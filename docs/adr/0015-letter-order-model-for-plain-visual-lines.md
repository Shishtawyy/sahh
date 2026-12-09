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
only when the calibrated probability that it is visual reaches 0.999, its positional cues agree,
and the repair lays out as the line again.

- **Model.** Character 4-grams over words padded with three leading boundaries and one trailing
  boundary, estimated with interpolated Kneser-Ney (discount 0.75). N-grams of order 3 and 4 seen
  fewer than 100 times are pruned, and backoff weights are recomputed so that each context still
  sums to one (ARPA backoff). N-grams that start a word keep their occurrence counts at lower
  orders, since only the boundary can precede them (Chen and Goodman, 1998). Log probabilities
  are stored in base 10 to two decimals.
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
- **Positional cues.** Transliterated names read reversed as readily as forward, so letter
  statistics alone never mark a line as visual. Clean words can end like the reversed article,
  such as بلا, فعلا and مثلا, so the article cue cannot stand alone either. The word-final letters
  must start more words of the line than they end, which clean Arabic words do not do, and the
  word-final letters and the article together must point to visual order. A line without such a
  word, such as a list of names, is never reordered.
- **Round trip.** Base letters carry no evidence of the paragraph direction, so a repair is kept
  only if UAX #9, with the direction taken from the repaired text, lays it out as the line
  again. A layout with mirrored brackets (rule L4), as some producers draw, is accepted when no
  direction gives the line back without mirroring and the brackets of the repair balance;
  otherwise the two layouts cannot be told apart. A clean line with balanced brackets, read
  reversed with its brackets swapped, also passes this round trip, so for such lines only the
  detector and the positional cues stand between clean text and a change.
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
  shipped threshold. The benchmark in `tests/benchmarks/` runs the shipped fixer and keeps a
  development set, used to choose the parameters above, apart from a held-out set that never
  chose a parameter. The held-out set was scored five times as failures found elsewhere were
  fixed, so a confirmation set from another source was added. One decision, accepting mirrored
  layouts only when brackets balance, was taken on the confirmation results; it can only block
  repairs. The benchmark page records the history. Tests fail if the false-positive rate of
  either set rises above the limit.

## Consequences

- Lines of base letters in visual order are repaired when they are long enough to give strong
  evidence. A line needs at least three distinct Arabic words to reach the threshold, so single
  words and most two- and three-word lines stay as they are: precision is chosen over recall.
- A visual line that is also the layout of a different logical line under the other paragraph
  direction, mostly markup or placeholders around Arabic text, can be repaired wrongly; the
  benchmark counts such lines.
- Lines in which no word starts with a word-final letter are never repaired: a fifth of visual
  lines of four words or more in the held-out and confirmation sets, nearly a third in the
  development set.
- Accepting mirrored layouts removes the round trip as a second guard for clean lines with
  balanced brackets; the benchmark still finds no such line changed.
- The Arabic pack grows by the model file. Persian and Urdu packs need their own models before
  their plain lines are repaired.
- Text whose letter statistics differ from the training text, such as transliterated foreign
  names, is the main risk of false positives; the positional cues keep such lines unchanged, and
  the benchmark reports false positives by line length.
- Retraining means updating the pinned sources and regenerating the table and the benchmark.
