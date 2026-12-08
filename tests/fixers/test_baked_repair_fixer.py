import arabic_reshaper
import pytest
from bidi import get_display

from lafz.core.fixer import Fixer, FixerFactory
from lafz.core.fixer_registry import FixerRegistry
from lafz.core.language_pack import LanguagePack
from lafz.fixers.baked_repair import BakedRepairFactory

RIGHT_TO_LEFT_EMBEDDING = chr(0x202B)
POP_DIRECTIONAL_FORMATTING = chr(0x202C)
SENTENCE = "ذهب الطلاب إلى المكتبة لاستعارة الكتب"


def _bake(text: str) -> str:
    return str(get_display(arabic_reshaper.reshape(text)))


@pytest.fixture
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


def test_factory_satisfies_the_plugin_contract(fixer: Fixer) -> None:
    factory = BakedRepairFactory()
    assert isinstance(factory, FixerFactory)
    assert isinstance(fixer, Fixer)
    assert factory.fixer_id == fixer.fixer_id == "baked_repair"
    assert factory.required_capabilities == frozenset({"baked_repair"})


def test_factory_is_registered_as_an_entry_point(arabic_pack: LanguagePack) -> None:
    registry = FixerRegistry.from_entry_points()
    assert registry.rejected == ()
    assert "baked_repair" in registry.compatible_fixer_ids(arabic_pack)


def test_repairs_shaped_visual_text(fixer: Fixer) -> None:
    assert fixer.fix(_bake(SENTENCE)) == SENTENCE


def test_repairs_shaped_text_in_logical_order(fixer: Fixer) -> None:
    assert fixer.fix(str(arabic_reshaper.reshape(SENTENCE))) == SENTENCE


def test_repairs_reversed_base_letters(fixer: Fixer) -> None:
    assert fixer.fix(SENTENCE[::-1]) == SENTENCE


def test_repairs_each_line_and_preserves_line_endings(fixer: Fixer) -> None:
    baked = f"{_bake(SENTENCE)}\r\nPython\n\n{_bake('مرحبا بالعالم')}\n"
    assert fixer.fix(baked) == f"{SENTENCE}\r\nPython\n\nمرحبا بالعالم\n"


def test_clean_text_is_unchanged(fixer: Fixer) -> None:
    text = f"{SENTENCE}\nلا يوجد اتصال بالإنترنت\n"
    assert fixer.fix(text) == text


def test_baked_text_is_detected_with_high_confidence(fixer: Fixer) -> None:
    detection = fixer.detect(_bake(SENTENCE))
    assert detection.confidence == 1.0
    assert "1 of 1" in detection.reason


def test_clean_text_is_not_detected(fixer: Fixer) -> None:
    assert fixer.detect(SENTENCE).confidence == 0.0


def test_text_without_script_letters_is_not_detected(fixer: Fixer) -> None:
    detection = fixer.detect("plain ASCII text ﻡ")
    assert detection.confidence == 0.0
    assert fixer.fix("plain ASCII text ﻡ") == "plain ASCII text ﻡ"


def test_confidence_is_weighted_by_script_letters_per_line(fixer: Fixer) -> None:
    detection = fixer.detect(f"{_bake('مرحبا')}\nمرحبا")
    assert detection.confidence == pytest.approx(0.5)
    assert "1 of 2" in detection.reason


def test_transposed_lam_alef_line_is_left_unchanged(fixer: Fixer) -> None:
    # Regression: a logical line extracted by Poppler from a Chromium PDF was reversed.
    line = f"{RIGHT_TO_LEFT_EMBEDDING}ال يوجد اتصال باإلنترنت{POP_DIRECTIONAL_FORMATTING}"
    assert fixer.fix(line) == line
