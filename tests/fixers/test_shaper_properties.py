import unicodedata
from typing import Final

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from sahh.core.script import Script
from sahh.fixers.common.bidi import reorder_and_mirror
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
def test_moving_marks_keeps_every_character(text: str) -> None:
    assert sorted(move_marks_before_bases(text)) == sorted(text)


@given(text=ARABIC_LINE)
def test_moving_marks_leaves_text_without_marks_unchanged(text: str) -> None:
    unmarked = "".join(char for char in text if unicodedata.bidirectional(char) != "NSM")
    assert move_marks_before_bases(unmarked) == unmarked


# Letters and harakat only, so each line is one right-to-left run that the reversal flips.
VOCALISED_CLUSTERS = st.lists(
    st.tuples(
        st.characters(min_codepoint=0x0628, max_codepoint=0x063A),
        st.text(alphabet=st.characters(min_codepoint=0x064B, max_codepoint=0x0652), max_size=3),
    ),
    min_size=1,
    max_size=8,
)


@given(clusters=VOCALISED_CLUSTERS)
def test_marks_follow_their_letter_in_logical_order_after_reversal(
    clusters: list[tuple[str, str]],
) -> None:
    logical = "".join(letter + marks for letter, marks in clusters)
    visual = "".join(letter + marks for letter, marks in reversed(clusters))
    assert reorder_and_mirror(move_marks_before_bases(logical), ()) == visual
