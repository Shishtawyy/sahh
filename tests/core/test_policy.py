import pytest

from lafz.core.detection import Detection
from lafz.core.policy import (
    DEFAULT_CONFIDENCE_THRESHOLD,
    ClipboardMode,
    ConfidencePolicy,
    PolicyDecision,
    apply_if_confident,
)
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


def _detection(confidence: float) -> Detection:
    return Detection(confidence, "test")


@pytest.mark.parametrize("confidence", [0.0, 0.6, 1.0])
def test_off_mode_never_acts(confidence: float) -> None:
    policy = ConfidencePolicy(ClipboardMode.OFF)
    assert policy.decide(_detection(confidence)) is PolicyDecision.IGNORE


@pytest.mark.parametrize(
    ("confidence", "decision"),
    [
        (0.59, PolicyDecision.IGNORE),
        (0.6, PolicyDecision.ASK),
        (0.9, PolicyDecision.ASK),
    ],
)
def test_ask_first_mode_asks_from_the_ask_threshold(
    confidence: float, decision: PolicyDecision
) -> None:
    policy = ConfidencePolicy(ClipboardMode.ASK_FIRST)
    assert policy.decide(_detection(confidence)) is decision


@pytest.mark.parametrize(
    ("confidence", "decision"),
    [
        (0.6, PolicyDecision.IGNORE),
        (0.84, PolicyDecision.IGNORE),
        (0.85, PolicyDecision.APPLY),
        (1.0, PolicyDecision.APPLY),
    ],
)
def test_auto_fix_mode_applies_only_from_the_stricter_threshold(
    confidence: float, decision: PolicyDecision
) -> None:
    policy = ConfidencePolicy(ClipboardMode.AUTO_FIX)
    assert policy.decide(_detection(confidence)) is decision


def test_policy_defaults_follow_adr_0003() -> None:
    policy = ConfidencePolicy()
    assert policy.mode is ClipboardMode.ASK_FIRST
    assert (policy.ask_threshold, policy.auto_fix_threshold) == (0.6, 0.85)


def test_thresholds_are_configurable() -> None:
    policy = ConfidencePolicy(ClipboardMode.ASK_FIRST, ask_threshold=0.3)
    assert policy.decide(_detection(0.3)) is PolicyDecision.ASK


@pytest.mark.parametrize("value", [-0.1, 1.5, float("nan")])
def test_thresholds_outside_the_unit_interval_are_rejected(value: float) -> None:
    with pytest.raises(InvalidConfidenceError, match="ask_threshold"):
        ConfidencePolicy(ask_threshold=value)
    with pytest.raises(InvalidConfidenceError, match="auto_fix_threshold"):
        ConfidencePolicy(auto_fix_threshold=value)


def test_modes_have_stable_setting_values() -> None:
    assert [mode.value for mode in ClipboardMode] == ["off", "ask_first", "auto_fix"]
