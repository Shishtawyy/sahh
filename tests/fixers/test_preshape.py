import pytest

from lafz.core.fixer import Fixer
from lafz.core.fixer_registry import FixerRegistry
from lafz.core.language_pack import LanguagePack
from lafz.core.script import Script
from lafz.errors import InvalidWrapWidthError
from lafz.fixers.preshape import PreshapeFactory, PreshapeFixer, ShapingMode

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
