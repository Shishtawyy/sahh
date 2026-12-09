import unicodedata
from typing import Final

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from sahh.core.script import Script
from sahh.core.shaping import JoiningType
from sahh.fixers.preshape.shaper import Shaper, move_marks_before_bases

NORMALIZATION: Final = "NFKC"
# The Arabic blocks, the joiner controls, and characters of other scripts that a line may mix.
ARABIC_LINE = st.text(
    alphabet=st.characters(min_codepoint=0x0600, max_codepoint=0x06FF)
    | st.characters(min_codepoint=0x0750, max_codepoint=0x077F)
    | st.sampled_from(["\u200c", "\u200d", " ", "a", "1", "(", "\u05d0"]),
    max_size=24,
)


@pytest.fixture(scope="module")
def shaper(arabic_script: Script) -> Shaper:
    assert arabic_script.shaping is not None
    return Shaper(arabic_script.shaping)


@given(text=ARABIC_LINE)
def test_folding_the_shaped_text_with_nfkc_returns_the_input(shaper: Shaper, text: str) -> None:
    assume(unicodedata.normalize(NORMALIZATION, text) == text)
    assert unicodedata.normalize(NORMALIZATION, shaper.shape(text)) == text


@given(text=ARABIC_LINE)
def test_shaping_twice_changes_nothing(shaper: Shaper, text: str) -> None:
    once = shaper.shape(text)
    assert shaper.shape(once) == once


def _marks(text: str) -> list[str]:
    return [char for char in text if unicodedata.category(char) == "Mn"]


@given(text=ARABIC_LINE)
def test_shaping_keeps_every_mark_in_order(shaper: Shaper, text: str) -> None:
    assert _marks(shaper.shape(text)) == _marks(text)


@given(text=ARABIC_LINE)
def test_moving_marks_keeps_every_character(shaper: Shaper, text: str) -> None:
    moved = move_marks_before_bases(text, shaper.table)
    assert sorted(moved) == sorted(text)


@given(text=ARABIC_LINE)
def test_moving_marks_leaves_text_without_marks_unchanged(shaper: Shaper, text: str) -> None:
    unmarked = "".join(
        char for char in text if shaper.table.joining_type(char) is not JoiningType.TRANSPARENT
    )
    assert move_marks_before_bases(unmarked, shaper.table) == unmarked
