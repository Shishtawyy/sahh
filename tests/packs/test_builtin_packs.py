from lafz.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources
from lafz.core.script import TextDirection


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
