"""Evidence on the letter order of lines whose letters carry no joining forms.

Base letters look the same in either order, so the order is read from letter statistics: each
word is scored read forward and read reversed under the language's character n-gram model,
and letters that belong at one end of a word in logical order are counted where they appear.
A logistic regression fitted offline turns the evidence into a probability (ADR 0015).
"""

import math
from dataclasses import dataclass

from sahh.core.letter_order import LetterOrderModel
from sahh.core.script import Script

SCORE_SCALE = 2.0
MIN_WORD_LETTERS = 2
SCORE_OFFSET = 1.0
# A line is repaired only from this probability up. Precision comes first, so the threshold is
# set by the false-positive rate on clean text (docs/benchmarks/plain-order-repair.md).
PLAIN_VISUAL_ORDER_THRESHOLD = 0.999


@dataclass(frozen=True, slots=True)
class OrderEvidence:
    """Order evidence of one line; positive values point to visual order.

    Attributes:
        likelihood_ratio: Sum over distinct words of the log-likelihood ratio, in nats, of the
            word read reversed against read forward, each clipped to the model's word evidence
            limit.
        word_final_letters: Words that start with a word-final letter, minus words that end
            with one.
        prefix: Words that end with the reversed word-initial prefix, minus words that start
            with the prefix; words no longer than the prefix are not counted.
        words: Number of distinct words of two letters or more read from the line.
    """

    likelihood_ratio: float
    word_final_letters: int
    prefix: int
    words: int


def measure_order_evidence(line: str, model: LetterOrderModel) -> OrderEvidence | None:
    """Return the order evidence of ``line``, or None if it holds no word of model letters.

    A single letter reads the same in both orders and is no word of evidence. Each distinct
    word counts once: a repeated word is no independent evidence, and a name the
    model misreads would otherwise outweigh any threshold by repetition alone.
    """
    words = list(dict.fromkeys(word for word in model.words(line) if len(word) >= MIN_WORD_LETTERS))
    if not words:
        return None
    limit = model.word_evidence_limit
    likelihood_ratio = sum(
        min(max(_word_likelihood_ratio(word, model), -limit), limit) for word in words
    )
    final = model.word_final_letters
    prefix = model.word_initial_prefix
    reversed_prefix = prefix[::-1]
    long_words = [word for word in words if len(word) > len(prefix)]
    return OrderEvidence(
        likelihood_ratio=likelihood_ratio,
        word_final_letters=sum(word[0] in final for word in words)
        - sum(word[-1] in final for word in words),
        prefix=sum(word.endswith(reversed_prefix) for word in long_words)
        - sum(word.startswith(prefix) for word in long_words),
        words=len(words),
    )


def _word_likelihood_ratio(word: str, model: LetterOrderModel) -> float:
    return model.word_log_likelihood(word[::-1]) - model.word_log_likelihood(word)


def _sigmoid(value: float) -> float:
    # Written for each sign so that exp never overflows on strong evidence.
    if value >= 0:
        return 1 / (1 + math.exp(-value))
    exponential = math.exp(value)
    return exponential / (1 + exponential)


def visual_order_probability(score: float) -> float:
    """Return the probability of visual order that a ``NgramOrder`` score stands for."""
    return (score + SCORE_OFFSET) / SCORE_SCALE


class NgramOrder:
    """Estimates the probability that a line without presentation forms is in visual order."""

    def __init__(self, script: Script, model: LetterOrderModel) -> None:
        """Create a detector.

        Args:
            script: Script whose letters the model must know for a line to be judged.
            model: Letter statistics and calibration of the language.
        """
        self._script = script
        self._model = model

    def probability(self, line: str) -> float | None:
        """Return the calibrated probability that ``line`` is in visual order.

        Returns None when the line holds no word of model letters, or a letter of the script
        that the model has no statistics for, such as a letter of another language written in
        the same script, since its words would be scored in pieces.
        """
        evidence = self._evidence(line)
        return None if evidence is None else self._calibrated(evidence)

    def score(self, line: str) -> float | None:
        """Return the probability mapped onto ``[-1, 1]``, positive for visual order.

        Returns None unless the word-final letters start more words than they end and the
        positional cues together point to visual order. Transliterated names read reversed as
        readily as forward, and clean words can end like the reversed article, so neither
        letter statistics nor the article cue alone marks a line.
        """
        evidence = self._evidence(line)
        if (
            evidence is None
            or evidence.word_final_letters <= 0
            or evidence.word_final_letters + evidence.prefix <= 0
        ):
            return None
        return SCORE_SCALE * self._calibrated(evidence) - SCORE_OFFSET

    def _evidence(self, line: str) -> OrderEvidence | None:
        if any(
            self._script.is_script_letter(char) and not self._model.knows(char) for char in line
        ):
            return None
        return measure_order_evidence(line, self._model)

    def _calibrated(self, evidence: OrderEvidence) -> float:
        calibration = self._model.calibration
        log_odds = (
            calibration.intercept
            + calibration.likelihood_weight * evidence.likelihood_ratio
            + calibration.word_final_weight * evidence.word_final_letters
            + calibration.prefix_weight * evidence.prefix
        )
        return _sigmoid(log_odds)
