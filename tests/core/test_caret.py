import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.caret import caret_steps, code_point_caret_steps


@pytest.mark.parametrize(
    ("text", "steps"),
    [
        ("", 0),
        ("qwas", 4),
        ("\u0636\u0635\u0634\u0633", 4),
        ("a\r\nb", 3),
        ("a\nb\rc", 5),
        ("\U0001f600x", 2),
        ("\u0628\u064e\u0627", 2),
        ("e\u0301", 1),
        ("\u2764\ufe0f", 1),
        ("\U0001f44d\U0001f3fd", 1),
        ("\U0001f468\u200d\U0001f469\u200d\U0001f467", 1),
        ("\U0001f1ea\U0001f1ec\U0001f1f8", 2),
        ("lone \udc80 half", 11),
    ],
)
def test_counts_one_step_per_caret_stop(text: str, steps: int) -> None:
    assert caret_steps(text) == steps


@pytest.mark.parametrize(
    ("text", "steps"),
    [
        ("", 0),
        ("a\r\nb", 3),
        ("a\nb\rc", 5),
        ("\U0001f600x", 2),
        ("\u0628\u0650\u0633\u0652\u0645\u0650", 6),
    ],
)
def test_counts_code_point_caret_stops_with_crlf_as_one(text: str, steps: int) -> None:
    assert code_point_caret_steps(text) == steps


@given(st.text(alphabet=st.characters(categories=("L", "N", "P", "Zs"))))
def test_text_without_marks_or_line_breaks_counts_one_step_per_code_point(text: str) -> None:
    assert caret_steps(text) == len(text)


def test_letters_joined_by_zwj_keep_their_own_steps() -> None:
    assert caret_steps("می‍خواهم") == 7


@pytest.mark.parametrize(
    ("text", "steps"),
    [
        ("가", 1),
        ("각", 1),
        ("각", 1),
        ("각ᆨ", 1),
        ("ᄀ가", 1),
        ("ᆨᄀ", 2),
    ],
)
def test_conjoining_hangul_jamo_form_one_step(text: str, steps: int) -> None:
    assert caret_steps(text) == steps
