"""Build the Arabic letter-order model from public-domain text.

Usage:
    uv run python -m tools.letter_order.build_letter_order \
        --bible path/to/Arabic.xml --common-voice path/to/sentence-collector.txt

Sources, both dedicated to the public domain under CC0 1.0, so statistics derived from them may
be redistributed without conditions:

- ``bibles/Arabic.xml`` of https://github.com/christos-c/bible-corpus at commit
  44e5fca1bfb369a5da2ee23ebc6f421c88489c5c (Smith and Van Dyck translation);
- ``server/data/ar/sentence-collector.txt`` of https://github.com/common-voice/common-voice at
  commit 7bcc6ce7cff6e08f50ca374275abacf8808d875f; its README states that the sentence text in
  ``server/data`` is released under CC0.

Their SHA-256 digests are checked before anything is computed. A seeded split holds sentences
out of training; they and a random fragment of each, paired with their visual versions, fit the
calibration. The model is a character 4-gram model with interpolated Kneser-Ney estimates,
pruned by occurrence count and renormalised with ARPA backoff weights (ADR 0015).
"""

import argparse
import hashlib
import logging
import math
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from xml.etree import ElementTree

from sahh.core.letter_order import BOUNDARY, LetterOrderModel, OrderCalibration
from sahh.core.pack_loader import load_script
from sahh.core.script import Script
from sahh.fixers.baked_repair.plain_order import NgramOrder, OrderEvidence, measure_order_evidence
from sahh.fixers.common.bidi import reorder_for_display

SOURCE_DIGESTS = {
    "bible": "18a8678bfc9a82b7c50ddd56562bcc0eb5cf7414d9a6e31daf3dbc6bb3810435",
    "common_voice": "438817d8a0de050edfe4d1da10c7b3d9d77702db44d446f9e08e53f012f6e27e",
}
ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "src" / "sahh" / "packs"
SCRIPT_FILE = PACKS / "scripts" / "arab.toml"
DEFAULT_OUTPUT = PACKS / "languages" / "ar" / "letter-order.toml"
VERSE_TAG = "seg"

ORDER = 4
DISCOUNT = 0.75
# Trigrams and 4-grams seen fewer times than this are left to their backoff; the value keeps the
# table small without raising false positives on the development set (docs/benchmarks).
MINIMUM_COUNT = 100
PRUNED_FROM_ORDER = 3
DECIMALS = 2
WORD_EVIDENCE_LIMIT = 3.0

# Hamza spelling on alef varies between sources, so the variants are scored as bare alef.
FOLDING = {"\u0623": "\u0627", "\u0625": "\u0627", "\u0622": "\u0627", "\u0671": "\u0627"}
TATWEEL = "\u0640"
# Hamza to ghain and feh to yeh: the letters of Modern Standard Arabic.
LETTER_BLOCKS = ((0x0621, 0x063A), (0x0641, 0x064A))
LETTERS = frozenset(
    chr(code) for first, last in LETTER_BLOCKS for code in range(first, last + 1)
) - frozenset(FOLDING)
# Ta marbuta and alef maksura end words; the article starts them.
WORD_FINAL_LETTERS = frozenset({"\u0629", "\u0649"})
WORD_INITIAL_PREFIX = "\u0627\u0644"

SPLIT_SEED = 20261209
FRAGMENT_SEED = 15
BIBLE_HELD_OUT = 1500
COMMON_VOICE_HELD_OUT = 3000
MAX_FRAGMENT_WORDS = 10
GRADIENT_STEPS = 400
LEARNING_RATE = 0.05
FEATURE_COUNT = 4
UNFITTED = OrderCalibration(0.0, 0.0, 0.0, 0.0)

_LOGGER = logging.getLogger(__name__)


class SourceMismatchError(Exception):
    """A training source is missing or is not the pinned file."""


@dataclass(frozen=True)
class TrainingSources:
    """Sentences of the training sources, in file order.

    Attributes:
        bible: The distinct verses of the Bible corpus.
        common_voice: The distinct sentences of Common Voice.
    """

    bible: tuple[str, ...]
    common_voice: tuple[str, ...]


def read_sources(bible: Path, common_voice: Path) -> TrainingSources:
    """Read both sources after checking their digests.

    Raises:
        SourceMismatchError: A file is missing or its SHA-256 digest differs from the pin.
    """
    bible_bytes = _verified_bytes(bible, SOURCE_DIGESTS["bible"])
    common_voice_text = _verified_bytes(common_voice, SOURCE_DIGESTS["common_voice"]).decode(
        "utf-8"
    )
    # The digest check pins the exact file before it is parsed, so the XML holds no entity
    # declarations or other untrusted constructs.
    # Repeated verses are kept once, so that none falls on both sides of the held-out split.
    verses = tuple(
        dict.fromkeys(
            verse.text.strip()
            for verse in ElementTree.fromstring(bible_bytes).iter(VERSE_TAG)  # noqa: S314
            if verse.text and verse.text.strip()
        )
    )
    sentences = tuple(
        dict.fromkeys(line.strip() for line in common_voice_text.splitlines() if line.strip())
    )
    return TrainingSources(verses, sentences)


def _verified_bytes(path: Path, digest: str) -> bytes:
    if not path.is_file():
        message = f"{path} not found"
        raise SourceMismatchError(message)
    content = path.read_bytes()
    if hashlib.sha256(content).hexdigest() != digest:
        message = f"{path} is not the pinned file (SHA-256 mismatch)"
        raise SourceMismatchError(message)
    return content


def split_held_out(
    sentences: Sequence[str], held_out: int, seed: int
) -> tuple[list[str], list[str]]:
    """Return the training sentences and ``held_out`` sentences drawn with ``seed``."""
    shuffled = list(sentences)
    random.Random(seed).shuffle(shuffled)
    return shuffled[held_out:], shuffled[:held_out]


def training_words(lines: Iterable[str]) -> list[str]:
    """Return the normalised words of ``lines`` as the model reads them."""
    vocabulary = LETTERS | {BOUNDARY}
    uniform = {letter: -math.log10(len(vocabulary)) for letter in vocabulary}
    reader = letter_order_model(uniform, {}, UNFITTED)
    return [word for line in lines for word in reader.words(line)]


def count_ngrams(words: Iterable[str], order: int) -> Counter[str]:
    """Return how often each n-gram up to ``order`` predicts a letter of the padded words.

    Each word is padded with ``order - 1`` boundaries before it and one after it, and every
    position from its first letter to the closing boundary counts once for each n-gram length.
    """
    counts: Counter[str] = Counter()
    history = order - 1
    for word in words:
        padded = BOUNDARY * history + word + BOUNDARY
        for end in range(history, len(padded)):
            for length in range(1, order + 1):
                counts[padded[end - length + 1 : end + 1]] += 1
    return counts


def kneser_ney(
    counts: Mapping[str, int], order: int, vocabulary: frozenset[str], discount: float
) -> dict[str, float]:
    """Return interpolated Kneser-Ney probabilities of every counted n-gram.

    The highest order uses occurrence counts and lower orders count the distinct letters that
    precede an n-gram (continuation counts), except n-grams that start a word, which keep their
    occurrence counts; the unigram level interpolates with the uniform
    distribution over ``vocabulary``, so every letter keeps a probability.
    """
    levels = _level_counts(counts, order)
    totals, types = _context_statistics(levels)
    probabilities: dict[str, float] = {}

    def probability(history: str, letter: str) -> float:
        ngram = history + letter
        if ngram in probabilities:
            return probabilities[ngram]
        total = totals[len(ngram)].get(history, 0)
        lower = 1 / len(vocabulary) if not history else probability(history[1:], letter)
        value = lower
        if total:
            seen = max(levels[len(ngram)].get(ngram, 0) - discount, 0.0)
            value = (seen + discount * types[len(ngram)][history] * lower) / total
        probabilities[ngram] = value
        return value

    for length in range(1, order + 1):
        for ngram in levels[length]:
            probability(ngram[:-1], ngram[-1])
    for letter in vocabulary:
        probability("", letter)
    return probabilities


def _level_counts(counts: Mapping[str, int], order: int) -> dict[int, Counter[str]]:
    levels: dict[int, Counter[str]] = {
        order: Counter({ngram: count for ngram, count in counts.items() if len(ngram) == order})
    }
    for length in range(order - 1, 0, -1):
        level: Counter[str] = Counter()
        for ngram in levels[length + 1]:
            level[ngram[1:]] += 1
        # Only the boundary can precede an n-gram that starts with it, so its continuation
        # count is always one; such n-grams keep their occurrence counts, as for sentence
        # starts in Chen and Goodman (1998).
        for ngram, count in counts.items():
            if len(ngram) == length > 1 and ngram.startswith(BOUNDARY):
                level[ngram] = count
        levels[length] = level
    return levels


def _context_statistics(
    levels: Mapping[int, Counter[str]],
) -> tuple[dict[int, Counter[str]], dict[int, Counter[str]]]:
    totals: dict[int, Counter[str]] = defaultdict(Counter)
    types: dict[int, Counter[str]] = defaultdict(Counter)
    for length, level in levels.items():
        for ngram, count in level.items():
            totals[length][ngram[:-1]] += count
            types[length][ngram[:-1]] += 1
    return totals, types


def backoff_model(
    probabilities: Mapping[str, float],
    counts: Mapping[str, int],
    order: int,
    minimum_count: int,
) -> tuple[dict[str, float], dict[str, float]]:
    """Return pruned base-10 log probabilities and the backoff weights that renormalise them.

    N-grams from ``PRUNED_FROM_ORDER`` up that occur fewer than ``minimum_count`` times are
    dropped. Each history's backoff weight gives the probability mass of its dropped letters
    to the shorter history in proportion, so every history still sums to one.
    """
    kept = {
        ngram: math.log10(value)
        for ngram, value in probabilities.items()
        if len(ngram) < PRUNED_FROM_ORDER or counts.get(ngram, 0) >= minimum_count
    }
    followers: dict[str, list[str]] = defaultdict(list)
    for ngram in kept:
        if len(ngram) > 1:
            followers[ngram[:-1]].append(ngram[-1])
    backoffs: dict[str, float] = {}
    for length in range(1, order):
        for history, letters in followers.items():
            if len(history) != length:
                continue
            kept_mass = sum(10 ** kept[history + letter] for letter in letters)
            shorter_mass = sum(
                10 ** _lookup(kept, backoffs, history[1:], letter) for letter in letters
            )
            if kept_mass < 1 and shorter_mass < 1:
                backoffs[history] = math.log10((1 - kept_mass) / (1 - shorter_mass))
    return kept, backoffs


def _lookup(
    ngrams: Mapping[str, float], backoffs: Mapping[str, float], history: str, letter: str
) -> float:
    if history + letter in ngrams or not history:
        return ngrams[history + letter]
    return backoffs.get(history, 0.0) + _lookup(ngrams, backoffs, history[1:], letter)


def rounded(values: Mapping[str, float], decimals: int) -> dict[str, float]:
    """Return ``values`` rounded to ``decimals`` places, with negative zero made zero."""
    return {key: round(value, decimals) + 0.0 for key, value in values.items()}


def calibration_examples(
    lines: Iterable[str], detector: NgramOrder, model: LetterOrderModel
) -> list[tuple[OrderEvidence, bool]]:
    """Return the evidence of each line and of its visual version, labelled visual or not.

    Lines that reordering leaves unchanged or that the detector cannot judge are skipped, as
    the fixer would never act on them.
    """
    examples: list[tuple[OrderEvidence, bool]] = []
    for line in lines:
        visual = reorder_for_display(line)
        if visual == line or detector.probability(line) is None:
            continue
        logical_evidence = measure_order_evidence(line, model)
        visual_evidence = measure_order_evidence(visual, model)
        if logical_evidence is None or visual_evidence is None:
            continue
        examples.extend(((logical_evidence, False), (visual_evidence, True)))
    return examples


def fragments(lines: Iterable[str], seed: int, max_words: int) -> list[str]:
    """Return one run of 1 to ``max_words`` consecutive words from each line."""
    generator = random.Random(seed)
    result: list[str] = []
    for line in lines:
        tokens = line.split()
        length = generator.randint(1, min(max_words, len(tokens)))
        start = generator.randint(0, len(tokens) - length)
        result.append(" ".join(tokens[start : start + length]))
    return result


def fit_calibration(
    examples: Sequence[tuple[OrderEvidence, bool]], steps: int, learning_rate: float
) -> OrderCalibration:
    """Fit a logistic regression by full-batch gradient descent from zero weights."""
    weights = [0.0] * FEATURE_COUNT
    features = [_features(evidence) for evidence, _ in examples]
    labels = [1.0 if visual else 0.0 for _, visual in examples]
    for _ in range(steps):
        gradient = [0.0] * FEATURE_COUNT
        for row, label in zip(features, labels, strict=True):
            error = _logistic(sum(w * x for w, x in zip(weights, row, strict=True))) - label
            for index, value in enumerate(row):
                gradient[index] += error * value
        weights = [
            weight - learning_rate * slope / len(examples)
            for weight, slope in zip(weights, gradient, strict=True)
        ]
    intercept, likelihood, word_final, prefix = weights
    return OrderCalibration(intercept, likelihood, word_final, prefix)


def _features(evidence: OrderEvidence) -> tuple[float, float, float, float]:
    return (1.0, evidence.likelihood_ratio, evidence.word_final_letters, evidence.prefix)


def _logistic(value: float) -> float:
    if value >= 0:
        return 1 / (1 + math.exp(-value))
    exponential = math.exp(value)
    return exponential / (1 + exponential)


def letter_order_model(
    ngrams: Mapping[str, float], backoffs: Mapping[str, float], calibration: OrderCalibration
) -> LetterOrderModel:
    """Return the Arabic model with the given statistics and calibration."""
    return LetterOrderModel(
        order=ORDER,
        ngrams=ngrams,
        backoffs=backoffs,
        folding=FOLDING,
        ignored=frozenset({TATWEEL}),
        word_final_letters=WORD_FINAL_LETTERS,
        word_initial_prefix=WORD_INITIAL_PREFIX,
        calibration=calibration,
        word_evidence_limit=WORD_EVIDENCE_LIMIT,
    )


def build_document(model: LetterOrderModel) -> str:
    """Return the TOML data file of ``model``."""
    calibration = model.calibration
    lines = [
        "# Generated by tools/letter_order/build_letter_order.py; do not edit by hand.",
        "# Built from CC0 text: the Arabic Bible of christos-c/bible-corpus (44e5fca1) and the",
        "# Arabic sentences of common-voice/common-voice (7bcc6ce7). See docs/adr/0015.",
        "schema_version = 1",
        f"order = {model.order}",
        f"word_evidence_limit = {model.word_evidence_limit}",
        f"ignored = {_string_list(model.ignored)}",
        f"word_final_letters = {_string_list(model.word_final_letters)}",
        f"word_initial_prefix = {_quoted(model.word_initial_prefix)}",
        "",
        "[folding]",
        *(f"{_quoted(key)} = {_quoted(value)}" for key, value in sorted(model.folding.items())),
        "",
        "[calibration]",
        f"intercept = {calibration.intercept!r}",
        f"likelihood_weight = {calibration.likelihood_weight!r}",
        f"word_final_weight = {calibration.word_final_weight!r}",
        f"prefix_weight = {calibration.prefix_weight!r}",
        "",
        "[ngrams]",
        *_number_lines(model.ngrams),
        "",
        "[backoffs]",
        *_number_lines(model.backoffs),
    ]
    return "\n".join(lines) + "\n"


def _number_lines(values: Mapping[str, float]) -> list[str]:
    return [
        f"{_quoted(key)} = {values[key]:.{DECIMALS}f}"
        for key in sorted(values, key=lambda key: (len(key), key))
    ]


def _quoted(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _string_list(items: Iterable[str]) -> str:
    return "[" + ", ".join(_quoted(item) for item in sorted(items)) + "]"


def build_model(sources: TrainingSources, script: Script) -> LetterOrderModel:
    """Train, prune and calibrate the model on ``sources``."""
    bible_training, bible_held_out = split_held_out(sources.bible, BIBLE_HELD_OUT, SPLIT_SEED)
    voice_training, voice_held_out = split_held_out(
        sources.common_voice, COMMON_VOICE_HELD_OUT, SPLIT_SEED
    )
    counts = count_ngrams(training_words(bible_training + voice_training), ORDER)
    vocabulary = LETTERS | {BOUNDARY}
    probabilities = kneser_ney(counts, ORDER, vocabulary, DISCOUNT)
    ngrams, backoffs = backoff_model(probabilities, counts, ORDER, MINIMUM_COUNT)
    statistics = letter_order_model(
        rounded(ngrams, DECIMALS), rounded(backoffs, DECIMALS), UNFITTED
    )
    held_out = bible_held_out + voice_held_out
    lines = held_out + fragments(held_out, FRAGMENT_SEED, MAX_FRAGMENT_WORDS)
    examples = calibration_examples(lines, NgramOrder(script, statistics), statistics)
    calibration = fit_calibration(examples, GRADIENT_STEPS, LEARNING_RATE)
    _LOGGER.info("%d n-grams, %d backoffs, %s", len(ngrams), len(backoffs), calibration)
    return letter_order_model(statistics.ngrams, statistics.backoffs, calibration)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--bible", type=Path, required=True, help="bible-corpus Arabic.xml")
    parser.add_argument(
        "--common-voice", type=Path, required=True, help="Common Voice sentence-collector.txt"
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        sources = read_sources(arguments.bible, arguments.common_voice)
    except SourceMismatchError as error:
        raise SystemExit(str(error)) from error
    model = build_model(sources, load_script(SCRIPT_FILE))
    arguments.output.write_text(build_document(model), encoding="utf-8", newline="\n")
    _LOGGER.info("wrote %s", arguments.output)


if __name__ == "__main__":
    main()
