"""Confidence-scored detection results."""

import math
from dataclasses import dataclass
from typing import Self

from lafz.errors import InvalidConfidenceError

MIN_CONFIDENCE = 0.0
MAX_CONFIDENCE = 1.0


def validate_unit_interval(value: float, name: str) -> None:
    """Raise if ``value`` is not a finite number in ``[0, 1]``.

    Args:
        value: The number to check.
        name: Name used in the error message.

    Raises:
        InvalidConfidenceError: If ``value`` is NaN or outside ``[0, 1]``.
    """
    if math.isnan(value) or not MIN_CONFIDENCE <= value <= MAX_CONFIDENCE:
        message = f"{name} must lie in [0, 1], got {value!r}"
        raise InvalidConfidenceError(message)


@dataclass(frozen=True, slots=True)
class Detection:
    """Outcome of asking a fixer whether text carries the defect it repairs.

    Attributes:
        confidence: Certainty in ``[0, 1]`` that the defect is present.
        reason: Short human-readable summary of the evidence.
    """

    confidence: float
    reason: str

    def __post_init__(self) -> None:
        validate_unit_interval(self.confidence, "confidence")

    @classmethod
    def none(cls, reason: str) -> Self:
        """Return a detection that found no evidence."""
        return cls(MIN_CONFIDENCE, reason)

    def meets(self, threshold: float) -> bool:
        """Return whether the confidence reaches ``threshold``.

        Raises:
            InvalidConfidenceError: If ``threshold`` is outside ``[0, 1]``.
        """
        validate_unit_interval(threshold, "threshold")
        return self.confidence >= threshold
