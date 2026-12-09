import arabic_reshaper
from bidi import get_display

from sahh.core.script import Script
from sahh.fixers.baked_repair.order import JoiningFormOrder

SENTENCE = "ذهب الطلاب إلى المكتبة"


def _shaped(text: str) -> str:
    return str(arabic_reshaper.reshape(text))


def test_joining_forms_score_visual_order_positive(arabic_script: Script) -> None:
    visual = str(get_display(_shaped(SENTENCE)))
    assert JoiningFormOrder(arabic_script).score(visual) == 1.0


def test_joining_forms_score_logical_order_negative(arabic_script: Script) -> None:
    assert JoiningFormOrder(arabic_script).score(_shaped(SENTENCE)) == -1.0


def test_joining_forms_give_no_evidence_without_presentation_forms(
    arabic_script: Script,
) -> None:
    assert JoiningFormOrder(arabic_script).score(SENTENCE) is None


def test_isolated_forms_give_no_joining_evidence(arabic_script: Script) -> None:
    # Letters that never join leave only isolated forms, so the line has no order evidence.
    visual = str(get_display(_shaped("أن أن")))
    assert JoiningFormOrder(arabic_script).score(visual) is None


def test_joining_forms_vote_inside_words_with_non_joining_letters(arabic_script: Script) -> None:
    # The visual form of this word starts and ends with isolated forms; only the transitions
    # between its letters show the order.
    visual = str(get_display(_shaped("الذي")))
    assert JoiningFormOrder(arabic_script).score(visual) == 1.0
    assert JoiningFormOrder(arabic_script).score(_shaped("الذي")) == -1.0


def test_joining_forms_skip_combining_marks(arabic_script: Script) -> None:
    fatha = chr(0x064E)
    visual = str(get_display(_shaped(SENTENCE)))
    voweled = "".join(char + fatha if char.isalpha() else char for char in visual)
    assert JoiningFormOrder(arabic_script).score(voweled) == 1.0
