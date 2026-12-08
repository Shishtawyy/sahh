import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.detection import Detection
from sahh.errors import InvalidConfidenceError, SahhError


@given(st.floats(min_value=0.0, max_value=1.0))
def test_accepts_confidence_in_unit_interval(confidence: float) -> None:
    assert Detection(confidence, "reason").confidence == confidence


@pytest.mark.parametrize("confidence", [-0.01, 1.01, math.nan, math.inf])
def test_rejects_confidence_outside_unit_interval(confidence: float) -> None:
    with pytest.raises(InvalidConfidenceError):
        Detection(confidence, "reason")


def test_invalid_confidence_is_a_value_error_and_a_project_error() -> None:
    assert issubclass(InvalidConfidenceError, ValueError)
    assert issubclass(InvalidConfidenceError, SahhError)


def test_none_reports_zero_confidence_with_reason() -> None:
    detection = Detection.none("no letters of the script")
    assert detection.confidence == 0.0
    assert detection.reason == "no letters of the script"


def test_meets_compares_against_threshold_inclusively() -> None:
    detection = Detection(0.6, "reason")
    assert detection.meets(0.6)
    assert not detection.meets(0.61)


def test_meets_rejects_threshold_outside_unit_interval() -> None:
    with pytest.raises(InvalidConfidenceError):
        Detection(0.5, "reason").meets(1.5)
