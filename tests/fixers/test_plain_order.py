import math
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from sahh.core.language_pack import LanguagePack
from sahh.core.letter_order import LetterOrderModel, OrderCalibration
from sahh.core.script import CodepointRange, Script, TextDirection
from sahh.fixers.baked_repair.plain_order import (
    NgramOrder,
    OrderEvidence,
    measure_order_evidence,
)
from sahh.fixers.common.bidi import reorder_for_display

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
    assert measure_order_evidence("ab aab", MODEL) == OrderEvidence(
        likelihood_ratio=-6.0, word_final_letters=-2, prefix=-2, words=2
    )


def test_reversed_words_give_positive_clipped_evidence() -> None:
    assert measure_order_evidence("baa, ba", MODEL) == OrderEvidence(
        likelihood_ratio=6.0, word_final_letters=2, prefix=2, words=2
    )


def test_a_word_no_longer_than_the_prefix_is_not_counted_for_it() -> None:
    evidence = measure_order_evidence("ab", replace(MODEL, word_initial_prefix="ab"))
    assert evidence is not None
    assert evidence.prefix == 0


def test_single_letters_give_no_evidence() -> None:
    assert measure_order_evidence("a b", MODEL) is None
    assert measure_order_evidence("a baa b ba", MODEL) == measure_order_evidence("baa ba", MODEL)


def test_likelihood_alone_never_scores_a_line_as_visual() -> None:
    # Names read reversed as readily as words; without a positional cue the line is not judged.
    without_cues = replace(
        MODEL,
        ngrams={**MODEL.ngrams, "c": -1.0},
        word_final_letters=frozenset({"c"}),
        word_initial_prefix="cc",
    )
    detector = NgramOrder(SCRIPT, without_cues)
    assert (detector.probability("baa ba") or 0.0) > 0.99
    assert detector.score("baa ba") is None


def test_the_reversed_prefix_alone_never_scores_a_line() -> None:
    # Clean words can end like the reversed article, so only a word-final letter at a word
    # start, which clean text never shows, lets a line be scored.
    with_other_letter = replace(MODEL, ngrams={**MODEL.ngrams, "c": -1.0})
    detector = NgramOrder(SCRIPT, with_other_letter)
    evidence = measure_order_evidence("caa cca", with_other_letter)
    assert evidence is not None
    assert (evidence.word_final_letters, evidence.prefix) == (0, 2)
    assert detector.probability("caa cca") is not None
    assert detector.score("caa cca") is None


def test_lines_whose_positional_cues_point_to_logical_order_are_not_scored() -> None:
    assert NgramOrder(SCRIPT, MODEL).score("ab aab") is None


def test_a_line_without_model_letters_has_no_evidence() -> None:
    assert measure_order_evidence("12 ...", MODEL) is None


def test_probability_applies_the_calibration() -> None:
    probability = NgramOrder(SCRIPT, MODEL).probability("baa ba")
    assert probability == pytest.approx(_sigmoid(6.0 + 0.5 * 2 + 0.25 * 2))


def test_logical_lines_are_unlikely_to_be_visual() -> None:
    probability = NgramOrder(SCRIPT, MODEL).probability("ab aab")
    assert probability == pytest.approx(_sigmoid(-7.5))


def test_a_script_letter_unknown_to_the_model_gives_no_evidence() -> None:
    assert NgramOrder(SCRIPT, MODEL).probability("baa ba c") is None


def test_letters_of_other_scripts_do_not_block_evidence() -> None:
    assert NgramOrder(SCRIPT, MODEL).probability("baa ba ZZ 12") is not None


def test_score_maps_the_probability_onto_the_order_detector_scale() -> None:
    detector: OrderDetector = NgramOrder(SCRIPT, MODEL)
    assert detector.score("baa ba") == pytest.approx(2 * _sigmoid(7.5) - 1)
    assert detector.score("12") is None


def test_a_repeated_word_counts_once() -> None:
    assert measure_order_evidence("ba ba ba", MODEL) == measure_order_evidence("ba", MODEL)


DOCUMENTS = Path(__file__).parents[1] / "fixtures" / "documents"
SHIPPED_THRESHOLD = 0.999


@pytest.fixture(scope="module")
def arabic_order(arabic_pack: LanguagePack) -> NgramOrder:
    assert arabic_pack.letter_order is not None
    return NgramOrder(arabic_pack.script, arabic_pack.letter_order)


def _sentences() -> list[str]:
    return (DOCUMENTS / "source.txt").read_text(encoding="utf-8").splitlines()


@pytest.mark.parametrize("sentence", _sentences())
def test_arabic_sentences_in_logical_order_are_judged_logical(
    arabic_order: NgramOrder, sentence: str
) -> None:
    probability = arabic_order.probability(sentence)
    assert probability is not None
    assert probability < 1 - SHIPPED_THRESHOLD


@pytest.mark.parametrize("sentence", _sentences())
def test_arabic_sentences_in_visual_order_are_judged_visual(
    arabic_order: NgramOrder, sentence: str
) -> None:
    probability = arabic_order.probability(reorder_for_display(sentence))
    assert probability is not None
    assert probability >= SHIPPED_THRESHOLD


def test_lines_extracted_in_visual_order_are_judged_visual(arabic_order: NgramOrder) -> None:
    extraction = (DOCUMENTS / "libreoffice-amiri__pdfminer.txt").read_text(encoding="utf-8")
    full_lines = extraction.splitlines()[0:6:2]
    assert all((arabic_order.probability(line) or 0.0) >= SHIPPED_THRESHOLD for line in full_lines)


def test_a_single_reversed_word_is_not_enough_evidence(arabic_order: NgramOrder) -> None:
    invoice = "\u0627\u0644\u0641\u0627\u062a\u0648\u0631\u0629"
    probability = arabic_order.probability(invoice[::-1])
    assert probability is not None
    assert probability < SHIPPED_THRESHOLD


def test_letters_outside_the_model_make_the_detector_abstain(arabic_order: NgramOrder) -> None:
    persian = "\u067e\u062f\u0631 \u0645\u0646 \u0627\u0632 \u0627\u06cc\u0646\u062c\u0627"
    assert arabic_order.probability(persian) is None
