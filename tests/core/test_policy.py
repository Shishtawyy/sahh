import pytest

from lafz.core.policy import DEFAULT_CONFIDENCE_THRESHOLD, apply_if_confident
from lafz.errors import InvalidConfidenceError
from tests.core.fakes import UppercaseFixer


def test_applies_fix_when_confidence_reaches_threshold() -> None:
    outcome = apply_if_confident(UppercaseFixer(), "abC", threshold=0.6)
    assert outcome.applied
    assert outcome.text == "ABC"
    assert outcome.detection.confidence == pytest.approx(2 / 3)


def test_leaves_text_unchanged_below_threshold() -> None:
    outcome = apply_if_confident(UppercaseFixer(), "aBC", threshold=0.6)
    assert not outcome.applied
    assert outcome.text == "aBC"


def test_default_threshold_matches_ask_first_mode() -> None:
    assert DEFAULT_CONFIDENCE_THRESHOLD == 0.6


def test_rejects_threshold_outside_unit_interval() -> None:
    with pytest.raises(InvalidConfidenceError):
        apply_if_confident(UppercaseFixer(), "abc", threshold=-0.1)
