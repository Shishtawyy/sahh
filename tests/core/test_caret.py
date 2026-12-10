import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.caret import caret_steps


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


@given(st.text(alphabet=st.characters(categories=("L", "N", "P", "Zs"))))
def test_text_without_marks_or_line_breaks_counts_one_step_per_code_point(text: str) -> None:
    assert caret_steps(text) == len(text)
