import dataclasses

import pytest

from sahh.core.fixer import Fixer
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.language_pack import LanguagePack
from sahh.core.script import Script
from sahh.errors import InvalidWrapWidthError, MissingShapingDataError
from sahh.fixers.preshape import PreshapeFactory, PreshapeFixer, ShapingMode

SALAM = "سلام"
SALAM_VISUAL = "ﻡﻼﺳ"
SALAM_SHAPED = "ﺳﻼﻡ"
ALAIKUM = "عليكم"
ALAIKUM_VISUAL = "ﻢﻜﻴﻠﻋ"


@pytest.fixture(scope="module")
def reversing(arabic_script: Script) -> PreshapeFixer:
    return PreshapeFixer(arabic_script)


@pytest.fixture(scope="module")
def shaping(arabic_script: Script) -> PreshapeFixer:
    return PreshapeFixer(arabic_script, ShapingMode.SHAPE_ONLY)


def test_shapes_and_reverses_by_default(reversing: PreshapeFixer) -> None:
    assert reversing.fix(SALAM) == SALAM_VISUAL


def test_shape_only_keeps_logical_order(shaping: PreshapeFixer) -> None:
    assert shaping.fix(SALAM) == SALAM_SHAPED


def test_brackets_read_correctly_after_reversal(reversing: PreshapeFixer) -> None:
    said_yes = "قال (نعم)"
    assert reversing.fix(said_yes) == "(ﻢﻌﻧ) ﻝﺎﻗ"


@pytest.mark.parametrize(
    ("text", "visual"),
    [
        (f"abc (x) {SALAM} ({ALAIKUM})", f"abc (x) ({ALAIKUM_VISUAL}) {SALAM_VISUAL}"),
        (f"{SALAM} :)", f"(: {SALAM_VISUAL}"),
        (f"1) {SALAM}", f"{SALAM_VISUAL} (1"),
    ],
)
def test_mirrors_only_brackets_in_right_to_left_runs(
    reversing: PreshapeFixer, text: str, visual: str
) -> None:
    assert reversing.fix(text) == visual


def test_digits_and_latin_runs_keep_their_order(reversing: PreshapeFixer) -> None:
    assert reversing.fix("رقم 42 abc") == "abc 42 ﻢﻗﺭ"


def test_reversed_harakat_follow_their_letters(reversing: PreshapeFixer) -> None:
    bikum = "بِكُمْ"
    assert reversing.fix(bikum) == "ﻢْﻜُﺑِ"


def test_shape_only_keeps_harakat(shaping: PreshapeFixer) -> None:
    assert shaping.fix("بِ") == "ﺏِ"


def test_word_ligatures_are_not_formed(shaping: PreshapeFixer) -> None:
    assert shaping.fix("الله") == "ﺍﻟﻠﻪ"


def test_shapes_each_line_and_keeps_line_endings(reversing: PreshapeFixer) -> None:
    text = f"{SALAM}\r\n{ALAIKUM}\n"
    assert reversing.fix(text) == f"{SALAM_VISUAL}\r\n{ALAIKUM_VISUAL}\n"


def test_wraps_in_logical_order_before_shaping(arabic_script: Script) -> None:
    fixer = PreshapeFixer(arabic_script, wrap_width=6)
    assert fixer.fix(f"{SALAM} {ALAIKUM}") == f"{SALAM_VISUAL}\n{ALAIKUM_VISUAL}"


def test_wrapping_reuses_the_line_ending(arabic_script: Script) -> None:
    fixer = PreshapeFixer(arabic_script, ShapingMode.SHAPE_ONLY, wrap_width=6)
    assert fixer.fix(f"{SALAM} {SALAM}\r\n") == f"{SALAM_SHAPED}\r\n{SALAM_SHAPED}\r\n"


def test_wrapping_never_splits_a_word(arabic_script: Script) -> None:
    fixer = PreshapeFixer(arabic_script, ShapingMode.SHAPE_ONLY, wrap_width=2)
    assert fixer.fix(SALAM) == SALAM_SHAPED


def test_wrapping_keeps_empty_lines(arabic_script: Script) -> None:
    fixer = PreshapeFixer(arabic_script, ShapingMode.SHAPE_ONLY, wrap_width=6)
    assert fixer.fix(f"\n{SALAM}") == f"\n{SALAM_SHAPED}"


@pytest.mark.parametrize("width", [0, -3])
def test_wrap_width_must_be_positive(arabic_script: Script, width: int) -> None:
    with pytest.raises(InvalidWrapWidthError, match="wrap width must be positive"):
        PreshapeFixer(arabic_script, wrap_width=width)


@pytest.mark.parametrize("text", ["", "hello (x) 42", "\n\n"])
def test_text_without_script_letters_is_unchanged(reversing: PreshapeFixer, text: str) -> None:
    assert reversing.fix(text) == text


@pytest.mark.parametrize("text", [SALAM_VISUAL, "שלום (עולם)", f"({SALAM_VISUAL}) abc"])
def test_text_without_unshaped_letters_is_unchanged(reversing: PreshapeFixer, text: str) -> None:
    assert reversing.fix(text) == text


@pytest.mark.parametrize("mode", list(ShapingMode))
def test_marks_before_any_letter_are_kept(arabic_script: Script, mode: ShapingMode) -> None:
    fixer = PreshapeFixer(arabic_script, mode)
    assert fixer.fix("\u064eب").count("\u064e") == 1
    assert fixer.fix("\u06e5 ب").count("\u06e5") == 1


def test_letters_without_presentation_forms_need_no_shaping(reversing: PreshapeFixer) -> None:
    stretched = reversing.fix("ســلام")
    assert reversing.fix(stretched) == stretched
    assert reversing.detect(stretched).confidence == 0.0


def test_shapes_only_lines_with_unshaped_letters(reversing: PreshapeFixer) -> None:
    assert reversing.fix(f"{SALAM}\n{SALAM_VISUAL}") == f"{SALAM_VISUAL}\n{SALAM_VISUAL}"


def test_wrapping_keeps_the_whitespace_of_lines_that_fit(arabic_script: Script) -> None:
    fixer = PreshapeFixer(arabic_script, ShapingMode.SHAPE_ONLY, wrap_width=80)
    assert fixer.fix(f"\t{SALAM}\t{SALAM}  ") == f"\t{SALAM_SHAPED}\t{SALAM_SHAPED}  "


def test_detection_counts_unshaped_script_letters(reversing: PreshapeFixer) -> None:
    detection = reversing.detect(f"{SALAM} {SALAM_VISUAL}")
    assert detection.confidence == pytest.approx(4 / 7)
    assert detection.reason == "4 of 7 script letters are unshaped"


def test_shaped_text_needs_no_shaping(reversing: PreshapeFixer) -> None:
    assert reversing.detect(SALAM_VISUAL).confidence == 0.0
    assert reversing.detect("abc").reason == "no unshaped script letters"


def test_fixer_satisfies_the_plugin_contract(reversing: PreshapeFixer) -> None:
    assert isinstance(reversing, Fixer)
    assert reversing.fixer_id == "preshape"


def test_factory_configures_mode_and_wrap_width(arabic_pack: LanguagePack) -> None:
    factory = PreshapeFactory(ShapingMode.SHAPE_ONLY, wrap_width=6)
    assert factory.fixer_id == "preshape"
    assert factory.required_capabilities == frozenset({"preshape"})
    assert factory.create(arabic_pack).fix(f"{SALAM} {SALAM}") == f"{SALAM_SHAPED}\n{SALAM_SHAPED}"


def test_registry_offers_the_fixer_for_the_arabic_pack(arabic_pack: LanguagePack) -> None:
    registry = FixerRegistry.from_entry_points()
    assert "preshape" in registry.compatible_fixer_ids(arabic_pack)
    assert registry.create("preshape", arabic_pack).fix(SALAM) == SALAM_VISUAL


def test_modes_have_stable_setting_values() -> None:
    assert [mode.value for mode in ShapingMode] == ["shape_and_reverse", "shape_only"]


def test_scripts_without_shaping_data_are_refused(arabic_script: Script) -> None:
    unshaped = dataclasses.replace(arabic_script, shaping=None)
    with pytest.raises(MissingShapingDataError, match="no shaping data"):
        PreshapeFixer(unshaped)
