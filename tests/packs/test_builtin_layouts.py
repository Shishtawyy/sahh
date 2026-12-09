import unicodedata

import pytest

from sahh.core.language_pack import LanguagePack
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources

# Every letter of the Arabic alphabet, the hamza carriers, taa marbuta and alef maqsura, which
# the Windows "Arabic (101)" layout places on dedicated keys.
ARABIC_LETTERS = "ابتثجحخدذرزسشصضطظعغفقكلمنهوي" + "ءأإآؤئةى"


@pytest.fixture(scope="module")
def arabic_pack() -> LanguagePack:
    return LanguagePackRegistry.load(entry_point_pack_sources()).get("ar")


@pytest.fixture(scope="module")
def layouts(arabic_pack: LanguagePack) -> tuple[KeyboardLayout, KeyboardLayout]:
    assert arabic_pack.swap_layouts is not None
    return arabic_pack.swap_layouts


def _typed(layout: KeyboardLayout, strokes: list[KeyStroke]) -> str:
    return "".join(layout.output(stroke) or "" for stroke in strokes)


def test_arabic_pack_swaps_arabic_101_and_us_english(
    arabic_pack: LanguagePack, layouts: tuple[KeyboardLayout, KeyboardLayout]
) -> None:
    assert arabic_pack.supports(frozenset({"layout_swap"}))
    assert [layout.layout_id for layout in layouts] == ["ar-101", "us"]


@pytest.mark.parametrize(
    ("positions", "arabic_word", "english_word"),
    [
        (("C06", "C05", "C02", "C05", "C06", "C09"), "السلام", "hgsghl"),
        (("D07", "C05", "C03", "C10", "C09"), "عليكم", "ugd;l"),
    ],
)
def test_the_same_keys_type_assalamu_alaykum_and_its_latin_garble(
    layouts: tuple[KeyboardLayout, KeyboardLayout],
    positions: tuple[str, ...],
    arabic_word: str,
    english_word: str,
) -> None:
    arabic, english = layouts
    keys = [KeyStroke(position, 1) for position in positions]
    assert _typed(arabic, keys) == arabic_word
    assert _typed(english, keys) == english_word


def test_lam_alef_keys_produce_two_code_points(
    layouts: tuple[KeyboardLayout, KeyboardLayout],
) -> None:
    arabic, _ = layouts
    assert arabic.output(KeyStroke("B05", 1)) == "لا"
    assert arabic.output(KeyStroke("B05", 2)) == "لآ"
    assert arabic.output(KeyStroke("C05", 2)) == "لأ"
    assert arabic.output(KeyStroke("D05", 2)) == "لإ"


def test_arabic_layout_types_every_letter(layouts: tuple[KeyboardLayout, KeyboardLayout]) -> None:
    arabic, _ = layouts
    typed = "".join(text for _, text in arabic.items())
    assert set(ARABIC_LETTERS) <= set(typed)


def test_us_layout_types_every_printable_ascii_character(
    layouts: tuple[KeyboardLayout, KeyboardLayout],
) -> None:
    _, english = layouts
    typed = {text for _, text in english.items()}
    assert typed == {chr(code) for code in range(0x21, 0x7F)}


def test_both_layouts_map_the_same_keys(layouts: tuple[KeyboardLayout, KeyboardLayout]) -> None:
    arabic, english = layouts
    assert [stroke for stroke, _ in arabic.items()] == [stroke for stroke, _ in english.items()]


def test_no_output_repeats_within_a_layout(layouts: tuple[KeyboardLayout, KeyboardLayout]) -> None:
    # A repeated output would make the reverse conversion ambiguous.
    for layout in layouts:
        outputs = [text for _, text in layout.items()]
        assert len(outputs) == len(set(outputs)), layout.layout_id


def test_arabic_layout_outputs_are_nfc(layouts: tuple[KeyboardLayout, KeyboardLayout]) -> None:
    arabic, _ = layouts
    for _, text in arabic.items():
        assert unicodedata.is_normalized("NFC", text), text


def test_builtin_layouts_declare_windows_klids_and_registry_lists_them() -> None:
    registry = LanguagePackRegistry.load(entry_point_pack_sources())
    by_id = {layout.layout_id: layout for layout in registry.layouts}
    assert by_id["ar-101"].windows_klid == "00000401"
    assert by_id["us"].windows_klid == "00000409"
