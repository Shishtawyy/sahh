from hypothesis import given
from hypothesis import strategies as st

from lafz.core.language_pack import LanguagePack
from lafz.core.layout import KeyboardLayout
from lafz.fixers.layout_swap import LayoutConversion, LayoutSwapFactory


def _layouts(pack: LanguagePack) -> tuple[KeyboardLayout, KeyboardLayout]:
    assert pack.swap_layouts is not None
    return pack.swap_layouts


def _typed_on(layout: KeyboardLayout) -> st.SearchStrategy[str]:
    keys = [output for _, output in layout.items()] + [" ", "\n"]
    return st.lists(st.sampled_from(keys)).map("".join)


@given(data=st.data())
def test_arabic_text_survives_a_round_trip_through_english(
    arabic_pack: LanguagePack, data: st.DataObject
) -> None:
    arabic, english = _layouts(arabic_pack)
    text = data.draw(_typed_on(arabic))
    to_english = LayoutConversion(arabic, english)
    to_arabic = LayoutConversion(english, arabic)
    assert to_arabic.convert(to_english.convert(text)) == text


@given(data=st.data())
def test_swapping_three_times_equals_swapping_once(
    arabic_pack: LanguagePack, data: st.DataObject
) -> None:
    fixer = LayoutSwapFactory().create(arabic_pack)
    text = data.draw(st.one_of(*(_typed_on(layout) for layout in _layouts(arabic_pack))))
    once = fixer.fix(text)
    assert fixer.fix(fixer.fix(once)) == once


@given(text=st.text())
def test_fix_accepts_any_text(arabic_pack: LanguagePack, text: str) -> None:
    fixer = LayoutSwapFactory().create(arabic_pack)
    assert isinstance(fixer.fix(text), str)
    assert 0.0 <= fixer.detect(text).confidence <= 1.0
