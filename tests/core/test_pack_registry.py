import logging
from importlib.metadata import EntryPoint
from pathlib import Path
from unittest import mock

import pytest

from sahh.core.pack_registry import (
    DirectoryPackSource,
    EntryPointPackSource,
    LanguagePackRegistry,
    pack_data_files,
)
from sahh.errors import LanguagePackError, PackNotFoundError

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
        name="broken", value="sahh.core.detection:Detection", group="sahh.language_packs"
    )
    registry = LanguagePackRegistry.load([EntryPointPackSource(entry_point)])
    assert registry.packs == ()
    assert "not a package" in registry.rejected[0].reason


def test_entry_point_that_cannot_be_imported_is_rejected() -> None:
    entry_point = EntryPoint(
        name="missing", value="sahh_missing_pack_module", group="sahh.language_packs"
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
        name="failing", value="tests.core.broken_plugin", group="sahh.language_packs"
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


LAYOUT = """
schema_version = 1
id = "{layout_id}"

[names]
en = "{layout_id}"

[keys]
D01 = ["q", "Q"]
"""

SWAP_TABLE = """
[layout_swap]
layouts = ["first", "second"]
"""


def _add_layouts(root: Path, *layout_ids: str) -> None:
    (root / "layouts").mkdir(parents=True, exist_ok=True)
    for layout_id in layout_ids:
        (root / "layouts" / f"{layout_id}.toml").write_text(
            LAYOUT.format(layout_id=layout_id), encoding="utf-8"
        )


def _add_swap_table(root: Path, pack_id: str) -> None:
    pack_file = root / "languages" / pack_id / "pack.toml"
    content = pack_file.read_text(encoding="utf-8").replace(
        "capabilities = []", 'capabilities = ["layout_swap"]'
    )
    pack_file.write_text(content + SWAP_TABLE, encoding="utf-8")


def test_packs_may_use_layouts_from_another_source(tmp_path: Path) -> None:
    base = _make_root(tmp_path / "base", scripts=("Test",))
    _add_layouts(base, "first", "second")
    addon = _make_root(tmp_path / "addon", packs=(("tt", "Test", "Addon"),))
    _add_swap_table(addon, "tt")
    registry = LanguagePackRegistry.load([DirectoryPackSource(base), DirectoryPackSource(addon)])
    swap_layouts = registry.get("tt").swap_layouts
    assert swap_layouts is not None
    assert [layout.layout_id for layout in swap_layouts] == ["first", "second"]


def test_invalid_layout_is_rejected(tmp_path: Path) -> None:
    root = _make_root(tmp_path)
    (root / "layouts").mkdir()
    (root / "layouts" / "bad.toml").write_text("schema_version = 1\n", encoding="utf-8")
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert "bad.toml" in registry.rejected[0].source


def test_later_source_overrides_earlier_layout_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    first = _make_root(tmp_path / "first")
    second = _make_root(tmp_path / "second")
    _add_layouts(first, "first")
    _add_layouts(second, "first")
    with caplog.at_level(logging.WARNING):
        LanguagePackRegistry.load([DirectoryPackSource(first), DirectoryPackSource(second)])
    assert "overrides layout 'first'" in caplog.text


def test_pack_data_files_lists_layouts_between_scripts_and_languages(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "T"),))
    _add_layouts(root, "first")
    names = [data_file.name for data_file in pack_data_files(root)]
    assert names == ["test.toml", "first.toml", "pack.toml"]


SHAPING = """
schema_version = 1
script = "{script_id}"
unicode_version = "17.0.0"

[joining_types]
D = ["0628-0628"]

[forms]
0628 = ["FE8F", "FE90", "FE91", "FE92"]

[ligatures]
"""


def _add_shaping(root: Path, script_id: str) -> None:
    (root / "shaping").mkdir(parents=True, exist_ok=True)
    (root / "shaping" / f"{script_id.lower()}.toml").write_text(
        SHAPING.format(script_id=script_id), encoding="utf-8"
    )


def test_shaping_data_attaches_to_its_script(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "T"),))
    _add_shaping(root, "Test")
    shaping = LanguagePackRegistry.load([DirectoryPackSource(root)]).get("tt").script.shaping
    assert shaping is not None
    assert shaping.unicode_version == "17.0.0"


def test_shaping_data_may_come_from_another_source(tmp_path: Path) -> None:
    base = _make_root(tmp_path / "base", scripts=("Test",), packs=(("tt", "Test", "T"),))
    addon = _make_root(tmp_path / "addon")
    _add_shaping(addon, "Test")
    registry = LanguagePackRegistry.load([DirectoryPackSource(base), DirectoryPackSource(addon)])
    assert registry.get("tt").script.shaping is not None


def test_shaping_data_for_an_unknown_script_is_rejected(tmp_path: Path) -> None:
    root = _make_root(tmp_path)
    _add_shaping(root, "Missing")
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert "unknown script 'Missing'" in registry.rejected[0].reason


def test_invalid_shaping_data_is_rejected(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",))
    (root / "shaping").mkdir()
    (root / "shaping" / "bad.toml").write_text("schema_version = 1\n", encoding="utf-8")
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert "bad.toml" in registry.rejected[0].source


def test_pack_data_files_lists_shaping_data_after_scripts(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "T"),))
    _add_shaping(root, "Test")
    _add_layouts(root, "first")
    folders = [Path(str(data_file)).parent.name for data_file in pack_data_files(root)]
    assert folders == ["scripts", "shaping", "layouts", "tt"]


def test_later_shaping_data_overrides_earlier_with_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    first = _make_root(tmp_path / "first", scripts=("Test",))
    second = _make_root(tmp_path / "second")
    _add_shaping(first, "Test")
    _add_shaping(second, "Test")
    with caplog.at_level(logging.WARNING):
        LanguagePackRegistry.load([DirectoryPackSource(first), DirectoryPackSource(second)])
    assert "overrides the shaping data of 'Test'" in caplog.text


LETTER_ORDER = """
schema_version = 1
order = 2
word_evidence_limit = 3.0
ignored = []
word_final_letters = ["B"]
word_initial_prefix = "A"

[folding]

[calibration]
intercept = 0.0
likelihood_weight = 1.0
word_final_weight = 0.0
prefix_weight = 0.0

[ngrams]
" " = -0.5
A = -0.5
B = -0.5

[backoffs]
"""


def _add_letter_order(root: Path, pack_id: str, content: str = LETTER_ORDER) -> None:
    pack_file = root / "languages" / pack_id / "pack.toml"
    pack_file.write_text(
        pack_file.read_text(encoding="utf-8").replace(
            "capabilities = []", 'capabilities = ["letter_order"]'
        ),
        encoding="utf-8",
    )
    (root / "languages" / pack_id / "letter-order.toml").write_text(content, encoding="utf-8")


def test_letter_order_data_is_loaded_from_the_pack_directory(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "Test"),))
    _add_letter_order(root, "tt")
    pack = LanguagePackRegistry.load([DirectoryPackSource(root)]).get("tt")
    assert pack.letter_order is not None
    assert pack.letter_order.alphabet == frozenset("AB")


def test_pack_with_invalid_letter_order_data_is_rejected(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "Test"),))
    _add_letter_order(root, "tt", LETTER_ORDER.replace("order = 2", "order = 1"))
    registry = LanguagePackRegistry.load([DirectoryPackSource(root)])
    assert registry.packs == ()
    assert "letter-order.toml" in registry.rejected[0].source
    assert "order must be at least" in registry.rejected[0].reason


def test_pack_data_files_lists_letter_order_data_after_its_pack(tmp_path: Path) -> None:
    root = _make_root(tmp_path, scripts=("Test",), packs=(("tt", "Test", "Test"),))
    _add_letter_order(root, "tt")
    names = [data_file.name for data_file in pack_data_files(root)]
    assert names == ["test.toml", "pack.toml", "letter-order.toml"]
