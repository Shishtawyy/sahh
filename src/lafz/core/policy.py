"""Confidence gate applied before any fix changes user text."""

from dataclasses import dataclass

from lafz.core.detection import Detection, validate_unit_interval
from lafz.core.fixer import Fixer

# Threshold of the default "ask first" clipboard mode; see docs/adr/0003.
DEFAULT_CONFIDENCE_THRESHOLD = 0.6


@dataclass(frozen=True, slots=True)
class FixOutcome:
    """Result of a gated fix.

    Attributes:
        text: Repaired text when ``applied``, otherwise the original text.
        detection: Evidence that decided the outcome.
        applied: Whether the fixer's output was used.
    """

    text: str
    detection: Detection
    applied: bool


def apply_if_confident(
    fixer: Fixer, text: str, threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
) -> FixOutcome:
    """Fix ``text`` only if the fixer's confidence reaches ``threshold``.

    Raises:
        InvalidConfidenceError: If ``threshold`` is outside ``[0, 1]``.
    """
    validate_unit_interval(threshold, "threshold")
    detection = fixer.detect(text)
    if detection.meets(threshold):
        return FixOutcome(fixer.fix(text), detection, applied=True)
    return FixOutcome(text, detection, applied=False)
