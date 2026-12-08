import pytest

from lafz.core.language_pack import LanguagePack
from lafz.core.script import CodepointRange, MirroredPair, Script, TextDirection

FULLWIDTH_CAPITAL_A = chr(0xFF21)

LATIN_AS_TEST_SCRIPT = Script(
    script_id="Test",
    direction=TextDirection.LTR,
    letter_ranges=(CodepointRange(0x41, 0x5A),),
    presentation_form_ranges=(CodepointRange(0xFF21, 0xFF3A),),
    word_ligature_ranges=(CodepointRange(0xFF3A, 0xFF3A),),
    mirrored_pairs=(MirroredPair("(", ")"),),
)


def test_codepoint_range_contains_its_bounds_only() -> None:
    letters = CodepointRange(0x41, 0x5A)
    assert letters.contains("A")
    assert letters.contains("Z")
    assert not letters.contains("a")


def test_word_ligatures_are_classified_by_their_ranges() -> None:
    assert LATIN_AS_TEST_SCRIPT.is_word_ligature(chr(0xFF3A))
    assert not LATIN_AS_TEST_SCRIPT.is_word_ligature(FULLWIDTH_CAPITAL_A)


def test_script_letter_requires_letter_category_inside_ranges() -> None:
    assert LATIN_AS_TEST_SCRIPT.is_script_letter("Q")
    assert LATIN_AS_TEST_SCRIPT.is_script_letter(FULLWIDTH_CAPITAL_A)
    assert not LATIN_AS_TEST_SCRIPT.is_script_letter("q")
    assert not LATIN_AS_TEST_SCRIPT.is_script_letter("1")


def test_presentation_forms_are_identified_by_range() -> None:
    assert LATIN_AS_TEST_SCRIPT.is_presentation_form(FULLWIDTH_CAPITAL_A)
    assert not LATIN_AS_TEST_SCRIPT.is_presentation_form("A")


def test_pack_supports_capability_subsets_only() -> None:
    pack = LanguagePack(
        pack_id="tt",
        names={"en": "Test"},
        script=LATIN_AS_TEST_SCRIPT,
        capabilities=frozenset({"baked_repair"}),
    )
    assert pack.supports(frozenset({"baked_repair"}))
    assert pack.supports(frozenset())
    assert not pack.supports(frozenset({"layout_swap"}))


@pytest.mark.parametrize(("language", "expected"), [("en", "Test"), ("xx", "tt")])
def test_pack_name_falls_back_to_identifier(language: str, expected: str) -> None:
    pack = LanguagePack("tt", {"en": "Test"}, LATIN_AS_TEST_SCRIPT, frozenset())
    assert pack.name_in(language) == expected
