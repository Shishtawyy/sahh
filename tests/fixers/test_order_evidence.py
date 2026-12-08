import arabic_reshaper
import pytest
from bidi import get_display

from lafz.core.script import Script
from lafz.fixers.baked_repair.order import JoiningFormOrder, LexicalOrder

RIGHT_TO_LEFT_EMBEDDING = chr(0x202B)
POP_DIRECTIONAL_FORMATTING = chr(0x202C)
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


def test_lexical_order_scores_reversed_base_letters_positive(arabic_script: Script) -> None:
    score = LexicalOrder(arabic_script).score(SENTENCE[::-1])
    assert score is not None
    assert score > 0


def test_lexical_order_scores_logical_text_as_not_visual(arabic_script: Script) -> None:
    score = LexicalOrder(arabic_script).score(SENTENCE)
    assert score is None or score <= 0


@pytest.mark.parametrize(
    "line",
    [
        "ال يوجد اتصال باإلنترنت",
        f"{RIGHT_TO_LEFT_EMBEDDING}ال يوجد اتصال باإلنترنت{POP_DIRECTIONAL_FORMATTING}",
    ],
    ids=["plain", "embedded"],
)
def test_lexical_order_gives_no_evidence_for_transposed_lam_alef(
    arabic_script: Script, line: str
) -> None:
    # Poppler extracts lam-alef ligatures as alef-lam in logical lines, which otherwise reads
    # as strong evidence of visual order.
    assert LexicalOrder(arabic_script).score(line) is None


def test_lexical_order_reads_presentation_forms_without_joining_evidence(
    arabic_script: Script,
) -> None:
    # Letters that never join leave only isolated forms, which carry no joining evidence.
    visual = str(get_display(_shaped("أن أن")))
    assert JoiningFormOrder(arabic_script).score(visual) is None
    score = LexicalOrder(arabic_script).score(visual)
    assert score is not None
    assert score > 0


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
