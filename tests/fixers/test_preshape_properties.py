import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.fixer import Fixer
from sahh.core.language_pack import LanguagePack
from sahh.fixers.baked_repair import BakedRepairFactory
from sahh.fixers.preshape import PreshapeFactory, ShapingMode
from tests.fixers.strategies import sentences


@pytest.fixture(scope="module")
def repair(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


@given(sentence=sentences, mode=st.sampled_from(ShapingMode))
def test_baked_repair_inverts_preshaping(
    arabic_pack: LanguagePack, repair: Fixer, sentence: str, mode: ShapingMode
) -> None:
    preshape = PreshapeFactory(mode).create(arabic_pack)
    assert repair.fix(preshape.fix(sentence)) == sentence


@given(text=st.text(), mode=st.sampled_from(ShapingMode))
def test_preshape_accepts_any_text(arabic_pack: LanguagePack, text: str, mode: ShapingMode) -> None:
    preshape = PreshapeFactory(mode, wrap_width=8).create(arabic_pack)
    assert isinstance(preshape.fix(text), str)
    assert 0.0 <= preshape.detect(text).confidence <= 1.0


ARABIC_BLOCK_TEXT = st.text(
    alphabet=st.characters(min_codepoint=0x0600, max_codepoint=0x06FF) | st.sampled_from(" a(1"),
    max_size=12,
)


@given(text=ARABIC_BLOCK_TEXT, mode=st.sampled_from(ShapingMode))
def test_preshaping_twice_changes_nothing(
    arabic_pack: LanguagePack, text: str, mode: ShapingMode
) -> None:
    preshape = PreshapeFactory(mode).create(arabic_pack)
    once = preshape.fix(text)
    assert preshape.fix(once) == once


def _marks(text: str) -> list[str]:
    return sorted(char for char in text if unicodedata.category(char) == "Mn")


@given(text=ARABIC_BLOCK_TEXT, mode=st.sampled_from(ShapingMode))
def test_preshaping_keeps_every_mark(
    arabic_pack: LanguagePack, text: str, mode: ShapingMode
) -> None:
    preshape = PreshapeFactory(mode).create(arabic_pack)
    assert _marks(preshape.fix(text)) == _marks(text)
