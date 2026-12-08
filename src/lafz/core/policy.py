"""Confidence gate applied before any fix changes user text."""

from dataclasses import dataclass
from enum import Enum, StrEnum

from lafz.core.detection import Detection, validate_unit_interval
from lafz.core.fixer import Fixer

# Thresholds of the "ask first" and "auto-fix" clipboard modes; see docs/adr/0003.
DEFAULT_CONFIDENCE_THRESHOLD = 0.6
DEFAULT_AUTO_FIX_THRESHOLD = 0.85


class ClipboardMode(StrEnum):
    """How copied text is handled when a fixer detects a defect in it."""

    OFF = "off"
    ASK_FIRST = "ask_first"
    AUTO_FIX = "auto_fix"


class PolicyDecision(Enum):
    """What to do with copied text."""

    IGNORE = "ignore"
    ASK = "ask"
    APPLY = "apply"


@dataclass(frozen=True, slots=True)
class ConfidencePolicy:
    """Decides from a detection whether copied text is left alone, offered or repaired.

    Auto-fix mode never falls back to asking: below its threshold the text is left alone, so
    a user who chose automation is not prompted.

    Attributes:
        mode: The clipboard mode the user chose.
        ask_threshold: Lowest confidence at which ask-first mode offers a fix.
        auto_fix_threshold: Lowest confidence at which auto-fix mode applies a fix.
    """

    mode: ClipboardMode = ClipboardMode.ASK_FIRST
    ask_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    auto_fix_threshold: float = DEFAULT_AUTO_FIX_THRESHOLD

    def __post_init__(self) -> None:
        validate_unit_interval(self.ask_threshold, "ask_threshold")
        validate_unit_interval(self.auto_fix_threshold, "auto_fix_threshold")

    def decide(self, detection: Detection) -> PolicyDecision:
        """Return the action the mode calls for at the detection's confidence."""
        if self.mode is ClipboardMode.ASK_FIRST and detection.meets(self.ask_threshold):
            return PolicyDecision.ASK
        if self.mode is ClipboardMode.AUTO_FIX and detection.meets(self.auto_fix_threshold):
            return PolicyDecision.APPLY
        return PolicyDecision.IGNORE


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
