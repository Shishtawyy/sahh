import logging
from importlib.metadata import EntryPoint
from pathlib import Path
from unittest import mock

import pytest

from lafz.core.pack_registry import (
    DirectoryPackSource,
    EntryPointPackSource,
    LanguagePackRegistry,
    pack_data_files,
)
from lafz.errors import LanguagePackError, PackNotFoundError

SCRIPT = """
schema_version = 1
id = "{script_id}"
direction = "ltr"
letter_ranges = ["0041-005A"]
presentation_form_ranges = []
word_ligature_ranges = []
mirrored_pairs = []
"""

PACK = """
schema_version = 1
id = "{pack_id}"
script = "{script_id}"
capabilities = []

[names]
en = "{name}"
"""


def _make_root(
    root: Path,
    *,
    scripts: tuple[str, ...] = (),
    packs: tuple[tuple[str, str, str], ...] = (),
) -> Path:
    (root / "scripts").mkdir(parents=True)
    (root / "languages").mkdir()
    for script_id in scripts:
        (root / "scripts" / f"{script_id.lower()}.toml").write_text(
            SCRIPT.format(script_id=script_id), encoding="utf-8"
        )
    for pack_id, script_id, name in packs:
        pack_dir = root / "languages" / pack_id
        pack_dir.mkdir()
        (pack_dir / "pack.toml").write_text(
            PACK.format(pack_id=pack_id, script_id=script_id, name=name), encoding="utf-8"
        )
    return root


def test_loads_packs_from_a_directory(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "Test"),))
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert [pack.pack_id for pack in registry.packs] == ["tt"]
    assert registry.get("tt").script.script_id == "Test"
    assert registry.rejected == ()


def test_packs_may_use_scripts_from_another_source(tmp_path: Path) -> None:
    base = _make_root(tmp_path / "base", scripts=("Test",))
    addon = _make_root(tmp_path / "addon", packs=(("tt", "Test", "Addon"),))
    registry = LanguagePackRegistry.load([DirectoryPackSource(base), DirectoryPackSource(addon)])
    assert registry.get("tt").name_in("en") == "Addon"


def test_later_source_overrides_earlier_pack_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    first = _make_root(tmp_path / "first", scripts=("Test",), packs=(("tt", "Test", "First"),))
    second = _make_root(tmp_path / "second", packs=(("tt", "Test", "Second"),))
    with caplog.at_level(logging.WARNING):
        registry = LanguagePackRegistry.load(
            [DirectoryPackSource(first), DirectoryPackSource(second)]
        )
    assert registry.get("tt").name_in("en") == "Second"
    assert "overrides" in caplog.text


def test_invalid_pack_is_rejected_without_blocking_others(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    root = _make_root(
        tmp_path, scripts=("Test",), packs=(("ok", "Test", "Ok"), ("bad", "Missing", "Bad"))
    )
    with caplog.at_level(logging.WARNING):
        registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert [pack.pack_id for pack in registry.packs] == ["ok"]
    assert len(registry.rejected) == 1
    assert "unknown script 'Missing'" in registry.rejected[0].reason
    assert "rejected" in caplog.text


def test_invalid_script_is_rejected(tmp_path: Path) -> None:
    root = _make_root(tmp_path)
    (root / "scripts" / "broken.toml").write_text("id = ", encoding="utf-8")
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert len(registry.rejected) == 1
    assert "broken.toml" in registry.rejected[0].source


def test_missing_directories_contribute_nothing(tmp_path: Path) -> None:
    registry = LanguagePackRegistry.load([DirectoryPackSource(tmp_path / "absent")])
    assert registry.packs == ()
    assert registry.rejected == ()


def test_unknown_pack_raises_lookup_error() -> None:
    registry = LanguagePackRegistry.load([])
    with pytest.raises(PackNotFoundError, match="'zz'"):
        registry.get("zz")
    assert issubclass(PackNotFoundError, LookupError)
    assert issubclass(PackNotFoundError, LanguagePackError)


def test_entry_point_that_is_not_a_module_is_rejected() -> None:
    entry_point = EntryPoint(
        name="broken", value="lafz.core.detection:Detection", group="lafz.language_packs"
    )
    registry = LanguagePackRegistry.load([EntryPointPackSource(entry_point)])
    assert registry.packs == ()
    assert "not a package" in registry.rejected[0].reason


def test_entry_point_that_cannot_be_imported_is_rejected() -> None:
    entry_point = EntryPoint(
        name="missing", value="lafz_missing_pack_module", group="lafz.language_packs"
    )
    registry = LanguagePackRegistry.load([EntryPointPackSource(entry_point)])
    assert registry.rejected[0].source == "entry point 'missing'"


def test_later_source_overrides_earlier_script(tmp_path: Path) -> None:
    first = _make_root(tmp_path / "first", scripts=("Test",))
    second = _make_root(tmp_path / "second", scripts=("Test",), packs=(("tt", "Test", "T"),))
    (second / "scripts" / "test.toml").write_text(
        SCRIPT.format(script_id="Test").replace('"ltr"', '"rtl"'), encoding="utf-8"
    )
    registry = LanguagePackRegistry.load([DirectoryPackSource(first), DirectoryPackSource(second)])
    assert registry.get("tt").script.direction == "rtl"


def test_unrelated_files_in_pack_root_are_ignored(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "T"),))
    (root / "scripts" / "README.md").write_text("notes", encoding="utf-8")
    (root / "languages" / "draft").mkdir()
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert [pack.pack_id for pack in registry.packs] == ["tt"]
    assert registry.rejected == ()


def test_directory_source_label_names_the_path(tmp_path: Path) -> None:
    assert str(tmp_path) in DirectoryPackSource(tmp_path).label


def test_entry_point_failing_on_import_is_rejected() -> None:
    entry_point = EntryPoint(
        name="failing", value="tests.core.broken_plugin", group="lafz.language_packs"
    )
    registry = LanguagePackRegistry.load([EntryPointPackSource(entry_point)])
    assert registry.packs == ()
    assert "faulty plugin" in registry.rejected[0].reason


def test_pack_data_files_lists_scripts_and_languages(tmp_path: Path) -> None:
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "test.toml").write_text("", encoding="utf-8")
    (tmp_path / "languages" / "tt").mkdir(parents=True)
    (tmp_path / "languages" / "tt" / "pack.toml").write_text("", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("", encoding="utf-8")
    names = sorted(data_file.name for data_file in pack_data_files(tmp_path))
    assert names == ["pack.toml", "test.toml"]


def test_unreadable_script_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "scripts" / "unreadable.toml").mkdir(parents=True)
    with mock.patch.object(Path, "is_file", return_value=True):
        registry = LanguagePackRegistry.load([DirectoryPackSource(tmp_path)])
    assert "cannot be read" in registry.rejected[0].reason
