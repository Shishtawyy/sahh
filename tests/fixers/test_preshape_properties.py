import pytest
from hypothesis import given
from hypothesis import strategies as st

from lafz.core.fixer import Fixer
from lafz.core.language_pack import LanguagePack
from lafz.fixers.baked_repair import BakedRepairFactory
from lafz.fixers.preshape import PreshapeFactory, ShapingMode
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
