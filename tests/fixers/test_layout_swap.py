import dataclasses

import pytest

from sahh.core.fixer import Fixer
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.language_pack import LanguagePack
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.errors import CapabilityMismatchError
from sahh.fixers.layout_swap import LayoutConversion, LayoutSwapFactory, LayoutSwapFixer


@pytest.fixture(scope="module")
def fixer(arabic_pack: LanguagePack) -> LayoutSwapFixer:
    return LayoutSwapFactory().create(arabic_pack)


def _layout(layout_id: str, outputs: dict[tuple[str, int], str]) -> KeyboardLayout:
    return KeyboardLayout(
        layout_id=layout_id,
        names={"en": layout_id},
        outputs={KeyStroke(position, level): text for (position, level), text in outputs.items()},
    )


@pytest.mark.parametrize(
    ("typed", "meant"),
    [
        ("lvpfh", "مرحبا"),
        ("hgsbl ugd;l", "السلام عليكم"),
        ("G", "لأ"),
        ("T", "لإ"),
        ("B", "لآ"),
        ("Hgfhv 2026?", "ألبار 2026؟"),
    ],
)
def test_converts_text_typed_on_the_wrong_layout(
    fixer: LayoutSwapFixer, typed: str, meant: str
) -> None:
    assert fixer.fix(typed) == meant
    assert fixer.fix(meant) == typed


def test_lam_alef_is_matched_as_one_key(fixer: LayoutSwapFixer) -> None:
    assert fixer.fix("لا") == "b"
    assert fixer.fix("gh") == "لا"


def test_lam_and_alef_typed_as_separate_keys_convert_to_arabic(fixer: LayoutSwapFixer) -> None:
    # Typists often press lam then alef instead of the lam-alef key; the reverse conversion
    # prefers the single key, so this direction is checked on its own.
    assert fixer.fix("hgsghl ugd;l") == "السلام عليكم"


def test_unmapped_characters_pass_through(fixer: LayoutSwapFixer) -> None:
    assert fixer.fix("lvpfh\t\U0001f600\n") == "مرحبا\t\U0001f600\n"


@pytest.mark.parametrize("text", ["", "   ", "2026", "h ا", "h ا 123"])
def test_text_without_a_clear_source_layout_is_unchanged(fixer: LayoutSwapFixer, text: str) -> None:
    assert fixer.fix(text) == text
    assert fixer.detect(text).confidence == 0.0


def test_detection_names_the_layout_the_text_was_typed_on(fixer: LayoutSwapFixer) -> None:
    detection = fixer.detect("lvpfh")
    assert detection.confidence == 1.0
    assert detection.reason == "5 of 5 characters belong only to layout 'us'"


def test_characters_of_the_other_layout_reduce_confidence(fixer: LayoutSwapFixer) -> None:
    assert fixer.detect("lvpfh مر").confidence == pytest.approx(3 / 7)


def test_reports_why_nothing_converts(fixer: LayoutSwapFixer) -> None:
    assert fixer.detect("2026").reason == "no characters belong to only one layout"
    assert fixer.detect("h ا").reason == "text mixes both layouts evenly"


def test_fixer_satisfies_the_plugin_contract(fixer: LayoutSwapFixer) -> None:
    assert isinstance(fixer, Fixer)
    assert fixer.fixer_id == "layout_swap"


def test_factory_requires_the_layout_swap_capability() -> None:
    factory = LayoutSwapFactory()
    assert factory.fixer_id == "layout_swap"
    assert factory.required_capabilities == frozenset({"layout_swap"})


def test_factory_rejects_a_pack_without_swap_layouts(arabic_pack: LanguagePack) -> None:
    pack = dataclasses.replace(arabic_pack, swap_layouts=None)
    with pytest.raises(CapabilityMismatchError, match="'ar' names no layouts to swap"):
        LayoutSwapFactory().create(pack)


def test_registry_offers_the_fixer_for_the_arabic_pack(arabic_pack: LanguagePack) -> None:
    registry = FixerRegistry.from_entry_points()
    assert "layout_swap" in registry.compatible_fixer_ids(arabic_pack)
    assert isinstance(registry.create("layout_swap", arabic_pack), LayoutSwapFixer)


def test_conversion_follows_the_first_key_for_repeated_outputs() -> None:
    source = _layout("source", {("D01", 1): "x", ("D02", 1): "x"})
    target = _layout("target", {("D01", 1): "a", ("D02", 1): "b"})
    assert LayoutConversion(source, target).convert("x") == "a"


def test_conversion_keeps_characters_whose_key_the_target_lacks() -> None:
    source = _layout("source", {("D01", 1): "x", ("D02", 1): "y"})
    target = _layout("target", {("D01", 1): "a"})
    assert LayoutConversion(source, target).convert("xy") == "ay"


def test_conversion_between_layouts_without_shared_keys_changes_nothing() -> None:
    source = _layout("source", {("D01", 1): "x"})
    target = _layout("target", {("D02", 1): "a"})
    conversion = LayoutConversion(source, target)
    assert conversion.convert("xyz") == "xyz"
    assert (conversion.source, conversion.target) == (source, target)


def test_keys_that_type_whitespace_are_no_evidence() -> None:
    first = _layout("first", {("E01", 1): "\u00a0", ("E02", 1): "a"})
    second = _layout("second", {("E01", 1): "x", ("E02", 1): "b"})
    swap = LayoutSwapFixer(first, second)
    assert swap.detect("\u00a0").confidence == 0.0
    assert swap.detect("a\u00a0\u00a0").confidence == 1.0
