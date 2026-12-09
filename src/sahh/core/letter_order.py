"""Character n-gram model of the letter order of words, populated from pack data.

The model is a backoff language model in the format of ARPA files: an n-gram that is stored
gives its probability directly, and one that is not falls back to the next shorter history,
weighted by the backoff weight of the history it left. Words are padded with boundaries so that
the first and last letters are scored in their position.
"""

import math
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from sahh.errors import InvalidLetterOrderDataError

BOUNDARY = " "
MIN_ORDER = 2
NONSPACING_MARK = "Mn"
LOG10_TO_NATURAL = math.log(10)


@dataclass(frozen=True, slots=True)
class OrderCalibration:
    """Logistic regression that turns order evidence into the probability of visual order.

    Attributes:
        intercept: Log odds of visual order without evidence.
        likelihood_weight: Weight of the summed log-likelihood ratios, reversed over forward.
        word_final_weight: Weight of word-final letters found at the start of words.
        prefix_weight: Weight of the word-initial prefix found reversed at the end of words.
    """

    intercept: float
    likelihood_weight: float
    word_final_weight: float
    prefix_weight: float

    def __post_init__(self) -> None:
        weights = (
            self.intercept,
            self.likelihood_weight,
            self.word_final_weight,
            self.prefix_weight,
        )
        if not all(math.isfinite(weight) for weight in weights):
            message = f"calibration weights must be finite numbers, got {weights!r}"
            raise InvalidLetterOrderDataError(message)


@dataclass(frozen=True, slots=True)
class LetterOrderModel:
    """Letter statistics of one language, with the data that reads words out of a line.

    Attributes:
        order: Length of the longest stored n-gram.
        ngrams: Base-10 log probability of each stored n-gram, the last character predicted.
        backoffs: Base-10 log backoff weight of each history that has one; absent means zero.
        folding: Letters scored as another letter, such as spelling variants.
        ignored: Characters skipped inside words; nonspacing marks are always skipped.
        word_final_letters: Letters that occur only at the end of a word in logical order.
        word_initial_prefix: A common prefix of words in logical order, such as an article.
        calibration: Weights that turn the evidence into a probability.
        word_evidence_limit: Largest log-likelihood ratio, in nats, one word may contribute.
    """

    order: int
    ngrams: Mapping[str, float]
    backoffs: Mapping[str, float]
    folding: Mapping[str, str]
    ignored: frozenset[str]
    word_final_letters: frozenset[str]
    word_initial_prefix: str
    calibration: OrderCalibration
    word_evidence_limit: float
    _alphabet: frozenset[str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self._check_order()
        self._check_values()
        alphabet = frozenset(ngram for ngram in self.ngrams if len(ngram) == 1) - {BOUNDARY}
        # Derived once: every character of every scored line is looked up in it.
        object.__setattr__(self, "_alphabet", alphabet)
        if BOUNDARY not in self.ngrams:
            message = "the word boundary needs a unigram probability"
            raise InvalidLetterOrderDataError(message)
        if not self.word_initial_prefix:
            message = "the word-initial prefix must not be empty"
            raise InvalidLetterOrderDataError(message)
        letters = {*self.folding.values(), *self.word_final_letters, *self.word_initial_prefix}
        if not letters <= alphabet:
            message = f"letters outside the alphabet: {sorted(letters - alphabet)!r}"
            raise InvalidLetterOrderDataError(message)
        if not self.word_evidence_limit > 0:
            message = f"the word evidence limit must be positive, got {self.word_evidence_limit!r}"
            raise InvalidLetterOrderDataError(message)
        # Frozen dataclasses do not freeze mutable containers handed to them.
        object.__setattr__(self, "ngrams", MappingProxyType(dict(self.ngrams)))
        object.__setattr__(self, "backoffs", MappingProxyType(dict(self.backoffs)))
        object.__setattr__(self, "folding", MappingProxyType(dict(self.folding)))

    def _check_order(self) -> None:
        if self.order < MIN_ORDER:
            message = f"order must be at least {MIN_ORDER}, got {self.order}"
            raise InvalidLetterOrderDataError(message)
        if any(not 0 < len(ngram) <= self.order for ngram in self.ngrams):
            message = f"an n-gram is empty or longer than the order {self.order}"
            raise InvalidLetterOrderDataError(message)
        if any(not 0 < len(history) < self.order for history in self.backoffs):
            message = f"a backoff history is empty or not shorter than the order {self.order}"
            raise InvalidLetterOrderDataError(message)

    def _check_values(self) -> None:
        if not all(math.isfinite(value) and value <= 0 for value in self.ngrams.values()):
            message = "every log probability must be a finite number at most zero"
            raise InvalidLetterOrderDataError(message)
        if not all(math.isfinite(value) for value in self.backoffs.values()):
            message = "every backoff weight must be a finite number"
            raise InvalidLetterOrderDataError(message)

    @property
    def alphabet(self) -> frozenset[str]:
        """Letters the model has statistics for, without the word boundary."""
        return self._alphabet

    def knows(self, char: str) -> bool:
        """Return whether ``char`` is a letter of the model, a folded letter or ignored."""
        return char in self._alphabet or char in self.folding or char in self.ignored

    def words(self, line: str) -> list[str]:
        """Return the runs of model letters in ``line``, folded, without marks."""
        words: list[str] = []
        current: list[str] = []
        alphabet = self._alphabet
        for char in line:
            if char in self.ignored or unicodedata.category(char) == NONSPACING_MARK:
                continue
            letter = self.folding.get(char, char)
            if letter in alphabet:
                current.append(letter)
            elif current:
                words.append("".join(current))
                current = []
        if current:
            words.append("".join(current))
        return words

    def log10_probability(self, history: str, letter: str) -> float:
        """Return the base-10 log probability of ``letter`` after ``history``.

        Raises:
            KeyError: If ``letter`` is neither a model letter nor the boundary.
        """
        ngram = history + letter
        if ngram in self.ngrams:
            return self.ngrams[ngram]
        if not history:
            return self.ngrams[letter]
        return self.backoffs.get(history, 0.0) + self.log10_probability(history[1:], letter)

    def word_log_likelihood(self, word: str) -> float:
        """Return the natural log probability of ``word`` between word boundaries.

        Raises:
            KeyError: If ``word`` holds a character that is not a model letter.
        """
        history_length = self.order - 1
        padded = BOUNDARY * history_length + word + BOUNDARY
        total = sum(
            self.log10_probability(padded[index - history_length : index], padded[index])
            for index in range(history_length, len(padded))
        )
        return total * LOG10_TO_NATURAL
