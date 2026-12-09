import arabic_reshaper
import pytest
from bidi import get_display
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.fixer import Fixer
from sahh.core.language_pack import LanguagePack
from sahh.fixers.baked_repair import BakedRepairFactory
from sahh.fixers.common.bidi import reorder_and_mirror
from tests.fixers.strategies import left_to_right_sentences, sentences


@pytest.fixture(scope="module")
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


@given(sentence=sentences)
def test_repair_inverts_shaping_and_visual_reordering(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(str(get_display(arabic_reshaper.reshape(sentence)))) == sentence


@given(sentence=sentences)
def test_repair_inverts_shaping_alone(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(str(arabic_reshaper.reshape(sentence))) == sentence


@given(sentence=sentences)
def test_clean_text_is_a_fixed_point(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(sentence) == sentence


@given(sentence=left_to_right_sentences)
def test_repair_inverts_baking_inside_left_to_right_lines(fixer: Fixer, sentence: str) -> None:
    baked = str(get_display(arabic_reshaper.reshape(sentence), base_dir="L"))
    assert fixer.fix(baked) == sentence


@given(text=st.text())
def test_repair_is_total(fixer: Fixer, text: str) -> None:
    repaired = fixer.fix(text)
    assert isinstance(repaired, str)
    assert fixer.detect(text).confidence >= 0.0


@given(
    sentence=sentences,
    surrogate=st.characters(categories=["Cs"]),
    position=st.integers(min_value=0),
)
def test_repair_is_total_on_baked_text_with_lone_surrogates(
    fixer: Fixer, sentence: str, surrogate: str, position: int
) -> None:
    # Lone surrogates reach the fixer from text decoded with errors="surrogateescape".
    baked = str(get_display(arabic_reshaper.reshape(sentence)))
    index = position % (len(baked) + 1)
    text = baked[:index] + surrogate + baked[index:]
    assert fixer.fix(text) == text


@given(sentence=sentences)
def test_plain_lines_in_visual_order_are_restored_or_left_unchanged(
    fixer: Fixer, sentence: str
) -> None:
    visual = str(get_display(sentence))
    assert fixer.fix(visual) in {sentence, visual}


@given(sentence=sentences)
def test_plain_lines_laid_out_with_mirrored_brackets_are_restored_or_left_unchanged(
    fixer: Fixer, arabic_pack: LanguagePack, sentence: str
) -> None:
    visual = reorder_and_mirror(sentence, arabic_pack.script.mirrored_pairs)
    assert fixer.fix(visual) in {sentence, visual}
