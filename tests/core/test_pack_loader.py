from pathlib import Path

import pytest

from lafz.core.pack_loader import load_language_pack, load_script
from lafz.core.script import CodepointRange, MirroredPair, Script, TextDirection
from lafz.errors import LanguagePackError, PackValidationError

VALID_SCRIPT = """
schema_version = 1
id = "Test"
direction = "rtl"
letter_ranges = ["0041-005A"]
presentation_form_ranges = ["FB50-FB5F"]
word_ligature_ranges = ["FB5E-FB5F"]
mirrored_pairs = [["(", ")"]]
"""

VALID_PACK = """
schema_version = 1
id = "tt"
script = "Test"
capabilities = ["baked_repair"]

[names]
en = "Test language"
"""


def _write(directory: Path, name: str, content: str) -> Path:
    path = directory / name
    path.write_text(content, encoding="utf-8")
    return path


@pytest.fixture
def script(tmp_path: Path) -> Script:
    return load_script(_write(tmp_path, "test.toml", VALID_SCRIPT))


def test_loads_script_fields(script: Script) -> None:
    assert script.script_id == "Test"
    assert script.direction is TextDirection.RTL
    assert script.letter_ranges == (CodepointRange(0x41, 0x5A),)
    assert script.presentation_form_ranges == (CodepointRange(0xFB50, 0xFB5F),)
    assert script.word_ligature_ranges == (CodepointRange(0xFB5E, 0xFB5F),)
    assert script.mirrored_pairs == (MirroredPair("(", ")"),)


def test_loads_language_pack_against_known_scripts(tmp_path: Path, script: Script) -> None:
    pack = load_language_pack(_write(tmp_path, "pack.toml", VALID_PACK), {"Test": script})
    assert pack.pack_id == "tt"
    assert pack.script is script
    assert pack.capabilities == frozenset({"baked_repair"})
    assert pack.name_in("en") == "Test language"


def test_pack_with_unknown_script_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(PackValidationError, match="unknown script 'Test'"):
        load_language_pack(_write(tmp_path, "pack.toml", VALID_PACK), {})


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        ("schema_version = 1", "schema_version = 2", "schema_version"),
        ('id = "Test"', "id = 7", "'id'"),
        ('id = "Test"', 'id = ""', "'id'"),
        ('direction = "rtl"', 'direction = "up"', "direction"),
        ('["0041-005A"]', '["005A-0041"]', "range"),
        ('["0041-005A"]', '["0041"]', "range"),
        ('["0041-005A"]', '["ZZZZ-005A"]', "range"),
        ('["0041-005A"]', '["0041-110000"]', "range"),
        ('word_ligature_ranges = ["FB5E-FB5F"]', "", "missing key 'word_ligature_ranges'"),
        ('["FB5E-FB5F"]', '["FB5F"]', "range"),
        ('[["(", ")"]]', '[["(", ")", "]"]]', "mirrored"),
        ('[["(", ")"]]', '[["((", ")"]]', "mirrored"),
        ('[["(", ")"]]', '[["(", 1]]', "mirrored"),
        ('[["(", ")"]]', '"()"', "mirrored"),
        ("schema_version = 1", "schema_version = 1\nextra = true", "unknown key 'extra'"),
    ],
)
def test_invalid_script_files_are_rejected(
    tmp_path: Path, original: str, replacement: str, message: str
) -> None:
    content = VALID_SCRIPT.replace(original, replacement)
    with pytest.raises(PackValidationError, match=message):
        load_script(_write(tmp_path, "bad.toml", content))


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        ('capabilities = ["baked_repair"]', "capabilities = [1]", "capabilities"),
        ('en = "Test language"', "en = 1", "names"),
        ('[names]\nen = "Test language"', 'names = "Test language"', "names"),
        ('script = "Test"', "", "missing key 'script'"),
    ],
)
def test_invalid_pack_files_are_rejected(
    tmp_path: Path, script: Script, original: str, replacement: str, message: str
) -> None:
    content = VALID_PACK.replace(original, replacement)
    with pytest.raises(PackValidationError, match=message):
        load_language_pack(_write(tmp_path, "bad.toml", content), {"Test": script})


def test_malformed_toml_is_reported_with_its_source(tmp_path: Path) -> None:
    path = _write(tmp_path, "broken.toml", "id = ")
    with pytest.raises(PackValidationError, match=r"broken\.toml"):
        load_script(path)


def test_validation_error_belongs_to_pack_error_hierarchy() -> None:
    assert issubclass(PackValidationError, LanguagePackError)


def test_file_that_cannot_be_read_is_a_validation_error(tmp_path: Path) -> None:
    # Reading a directory fails with OSError on every platform, like a file without read
    # permission, which must reject the file instead of stopping discovery.
    unreadable = tmp_path / "unreadable.toml"
    unreadable.mkdir()
    with pytest.raises(PackValidationError, match="cannot be read"):
        load_script(unreadable)


def test_file_that_is_not_utf8_is_a_validation_error(tmp_path: Path) -> None:
    latin1 = tmp_path / "latin1.toml"
    latin1.write_bytes(b'id = "\xe9"\n')
    with pytest.raises(PackValidationError, match="not valid UTF-8"):
        load_script(latin1)
