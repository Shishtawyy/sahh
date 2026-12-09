import math
from typing import TYPE_CHECKING

import pytest

from sahh.core.letter_order import LetterOrderModel, OrderCalibration
from sahh.core.script import CodepointRange, Script, TextDirection
from sahh.fixers.baked_repair.plain_order import (
    NgramOrder,
    OrderEvidence,
    measure_order_evidence,
)

if TYPE_CHECKING:
    from sahh.fixers.baked_repair.order import OrderDetector

# Words of this toy language start with a and end with b; every other pair is penalised.
MODEL = LetterOrderModel(
    order=2,
    ngrams={" ": -0.5, "a": -0.5, "b": -0.5, " a": -0.1, "ab": -0.1, "b ": -0.1},
    backoffs={" ": -1.0, "a": -1.0, "b": -1.0},
    folding={},
    ignored=frozenset(),
    word_final_letters=frozenset({"b"}),
    word_initial_prefix="a",
    calibration=OrderCalibration(
        intercept=0.0, likelihood_weight=1.0, word_final_weight=0.5, prefix_weight=0.25
    ),
    word_evidence_limit=3.0,
)
SCRIPT = Script(
    script_id="Test",
    direction=TextDirection.RTL,
    letter_ranges=(CodepointRange(ord("a"), ord("z")),),
    presentation_form_ranges=(),
    word_ligature_ranges=(),
    mirrored_pairs=(),
)


def _sigmoid(value: float) -> float:
    return 1 / (1 + math.exp(-value))


def test_logical_words_give_negative_clipped_evidence() -> None:
    assert measure_order_evidence("ab ab", MODEL) == OrderEvidence(
        likelihood_ratio=-6.0, word_final_letters=-2, prefix=-2, words=2
    )


def test_reversed_words_give_positive_clipped_evidence() -> None:
    assert measure_order_evidence("ba, ba", MODEL) == OrderEvidence(
        likelihood_ratio=6.0, word_final_letters=2, prefix=2, words=2
    )


def test_a_word_no_longer_than_the_prefix_is_not_counted_for_it() -> None:
    evidence = measure_order_evidence("a", MODEL)
    assert evidence is not None
    assert evidence.prefix == 0
    assert evidence.likelihood_ratio == 0.0


def test_a_line_without_model_letters_has_no_evidence() -> None:
    assert measure_order_evidence("12 ...", MODEL) is None


def test_probability_applies_the_calibration() -> None:
    probability = NgramOrder(SCRIPT, MODEL).probability("ba ba")
    assert probability == pytest.approx(_sigmoid(6.0 + 0.5 * 2 + 0.25 * 2))


def test_logical_lines_are_unlikely_to_be_visual() -> None:
    probability = NgramOrder(SCRIPT, MODEL).probability("ab ab")
    assert probability == pytest.approx(_sigmoid(-7.5))


def test_a_script_letter_unknown_to_the_model_gives_no_evidence() -> None:
    assert NgramOrder(SCRIPT, MODEL).probability("ba ba c") is None


def test_letters_of_other_scripts_do_not_block_evidence() -> None:
    assert NgramOrder(SCRIPT, MODEL).probability("ba ba ZZ 12") is not None


def test_score_maps_the_probability_onto_the_order_detector_scale() -> None:
    detector: OrderDetector = NgramOrder(SCRIPT, MODEL)
    assert detector.score("ba ba") == pytest.approx(2 * _sigmoid(7.5) - 1)
    assert detector.score("12") is None
