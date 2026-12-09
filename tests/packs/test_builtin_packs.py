import unicodedata

from sahh.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources
from sahh.core.script import TextDirection


def test_built_in_packs_are_published_through_entry_points() -> None:
    sources = entry_point_pack_sources()
    assert "entry point 'builtin'" in [source.label for source in sources]


def test_arabic_pack_loads_without_rejections() -> None:
    registry = LanguagePackRegistry.load(entry_point_pack_sources())
    assert registry.rejected == ()
    arabic = registry.get("ar")
    assert arabic.script.script_id == "Arab"
    assert arabic.script.direction is TextDirection.RTL
    assert arabic.supports(frozenset({"baked_repair"}))
    assert arabic.name_in("ar") == "العربية"


def test_arabic_script_classifies_letters_and_presentation_forms() -> None:
    script = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar").script
    assert script.is_script_letter("م")
    assert script.is_script_letter("ﻡ")
    assert script.is_presentation_form("ﻡ")
    assert not script.is_presentation_form("م")
    assert not script.is_script_letter("١")


def test_arabic_mirrored_pairs_are_the_bidi_paired_brackets() -> None:
    # UAX #9 pairs only these brackets; "<", ">" and guillemets also act as operators or
    # quotation marks, whose direction carries meaning that a repair must not flip.
    script = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar").script
    pairs = {(pair.opening, pair.closing) for pair in script.mirrored_pairs}
    assert pairs == {("(", ")"), ("[", "]"), ("{", "}")}


def test_arabic_pack_declares_exactly_the_implemented_capabilities() -> None:
    arabic = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar")
    assert arabic.capabilities == frozenset(
        {"baked_repair", "layout_swap", "letter_order", "preshape"}
    )


def test_arabic_pack_carries_its_letter_order_model() -> None:
    model = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar").letter_order
    assert model is not None
    assert model.order == 4
    assert "\u0629" in model.word_final_letters


def test_arabic_word_ligatures_are_the_presentation_forms_of_whole_words() -> None:
    script = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar").script
    assert script.is_word_ligature("ﷲ")
    assert script.is_word_ligature("ﷺ")
    assert not script.is_word_ligature("ﻻ")
    assert not script.is_word_ligature("﷽")


PRESENTATION_FORMS_B = range(0xFE70, 0xFEFF)
FORM_TAGS = ("<isolated>", "<final>", "<initial>", "<medial>")


def _letter_forms_in_presentation_forms_b() -> dict[str, tuple[str, str]]:
    # Python's own Unicode tables check the generated data independently of the generator.
    forms: dict[str, tuple[str, str]] = {}
    for codepoint in PRESENTATION_FORMS_B:
        tag, *bases = unicodedata.decomposition(chr(codepoint)).split() or [""]
        letters = "".join(chr(int(base, 16)) for base in bases)
        if tag in FORM_TAGS and all(unicodedata.category(char) == "Lo" for char in letters):
            forms[chr(codepoint)] = (tag, letters)
    return forms


def test_arabic_shaping_data_covers_every_letter_form_of_presentation_forms_b() -> None:
    shaping = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar").script.shaping
    assert shaping is not None
    generated = {
        form: (FORM_TAGS[index], letters)
        for table in (shaping.forms, shaping.ligatures)
        for letters, contextual in table.items()
        for index, form in enumerate(
            (contextual.isolated, contextual.final, contextual.initial, contextual.medial)
        )
        if form is not None and 0xFE70 <= ord(form) <= 0xFEFF
    }
    assert generated == _letter_forms_in_presentation_forms_b()
    assert shaping.unicode_version == "17.0.0"
