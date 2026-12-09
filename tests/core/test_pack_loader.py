import dataclasses
from pathlib import Path

import pytest

from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.pack_loader import (
    load_language_pack,
    load_layout,
    load_letter_order,
    load_script,
    load_shaping,
)
from sahh.core.script import CodepointRange, MirroredPair, Script, TextDirection
from sahh.core.shaping import ContextualForms, JoiningType
from sahh.errors import LanguagePackError, PackValidationError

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


VALID_LAYOUT = """
schema_version = 1
id = "test-layout"

[names]
en = "Test layout"

[keys]
D01 = ["q", "Q"]
B05 = ["xy"]
"""

SWAP_PACK = (
    VALID_PACK.replace('["baked_repair"]', '["baked_repair", "layout_swap"]')
    + """
[layout_swap]
layouts = ["test-layout", "other-layout"]
"""
)


@pytest.fixture
def layouts(tmp_path: Path) -> dict[str, KeyboardLayout]:
    first = load_layout(_write(tmp_path, "first.toml", VALID_LAYOUT))
    second = load_layout(
        _write(tmp_path, "second.toml", VALID_LAYOUT.replace("test-layout", "other-layout"))
    )
    return {first.layout_id: first, second.layout_id: second}


def test_loads_layout_fields(tmp_path: Path) -> None:
    layout = load_layout(_write(tmp_path, "layout.toml", VALID_LAYOUT))
    assert layout.layout_id == "test-layout"
    assert layout.name_in("en") == "Test layout"
    assert dict(layout.items()) == {
        KeyStroke("B05", 1): "xy",
        KeyStroke("D01", 1): "q",
        KeyStroke("D01", 2): "Q",
    }


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        ('D01 = ["q", "Q"]', 'Z01 = ["q"]', "position"),
        ('D01 = ["q", "Q"]', 'D01 = ["q", "Q", "x"]', "level"),
        ('D01 = ["q", "Q"]', "D01 = []", "'D01'"),
        ('D01 = ["q", "Q"]', 'D01 = ["", "Q"]', "empty"),
        ('D01 = ["q", "Q"]', 'D01 = "q"', "'D01'"),
        ('D01 = ["q", "Q"]', "D01 = [1]", "'D01'"),
        ('id = "test-layout"', "", "missing key 'id'"),
    ],
)
def test_invalid_layout_files_are_rejected(
    tmp_path: Path, original: str, replacement: str, message: str
) -> None:
    content = VALID_LAYOUT.replace(original, replacement)
    with pytest.raises(PackValidationError, match=message):
        load_layout(_write(tmp_path, "bad.toml", content))


def test_pack_without_layout_swap_has_no_swap_layouts(tmp_path: Path, script: Script) -> None:
    pack = load_language_pack(_write(tmp_path, "pack.toml", VALID_PACK), {"Test": script})
    assert pack.swap_layouts is None


def test_pack_references_two_layouts_to_swap(
    tmp_path: Path, script: Script, layouts: dict[str, KeyboardLayout]
) -> None:
    pack = load_language_pack(_write(tmp_path, "pack.toml", SWAP_PACK), {"Test": script}, layouts)
    assert pack.swap_layouts == (layouts["test-layout"], layouts["other-layout"])


@pytest.mark.parametrize(
    ("replacement", "message"),
    [
        ('layouts = ["test-layout", "missing"]', "unknown layout 'missing'"),
        ('layouts = ["test-layout"]', "two different layouts"),
        ('layouts = ["test-layout", "test-layout"]', "two different layouts"),
        ('layouts = "test-layout"', "'layouts'"),
        ("other = 1", "unknown key 'other'"),
    ],
)
def test_invalid_layout_swap_tables_are_rejected(
    tmp_path: Path,
    script: Script,
    layouts: dict[str, KeyboardLayout],
    replacement: str,
    message: str,
) -> None:
    content = SWAP_PACK.replace('layouts = ["test-layout", "other-layout"]', replacement)
    with pytest.raises(PackValidationError, match=message):
        load_language_pack(_write(tmp_path, "bad.toml", content), {"Test": script}, layouts)


def test_layout_swap_capability_requires_a_layout_swap_table(
    tmp_path: Path, script: Script
) -> None:
    content = VALID_PACK.replace('["baked_repair"]', '["baked_repair", "layout_swap"]')
    with pytest.raises(PackValidationError, match="capability 'layout_swap' needs a"):
        load_language_pack(_write(tmp_path, "bad.toml", content), {"Test": script})


def test_layout_swap_table_requires_the_layout_swap_capability(
    tmp_path: Path, script: Script, layouts: dict[str, KeyboardLayout]
) -> None:
    content = SWAP_PACK.replace('"baked_repair", "layout_swap"', '"baked_repair"')
    with pytest.raises(PackValidationError, match="needs the capability 'layout_swap'"):
        load_language_pack(_write(tmp_path, "bad.toml", content), {"Test": script}, layouts)


def test_layout_swap_must_be_a_table(tmp_path: Path, script: Script) -> None:
    content = VALID_PACK.replace("schema_version = 1", 'schema_version = 1\nlayout_swap = "x"')
    with pytest.raises(PackValidationError, match="'layout_swap' must be a table"):
        load_language_pack(_write(tmp_path, "bad.toml", content), {"Test": script})


def test_layout_keys_must_be_a_table(tmp_path: Path) -> None:
    content = 'schema_version = 1\nid = "x"\nkeys = 1\n[names]\nen = "X"\n'
    with pytest.raises(PackValidationError, match="'keys' must be a table"):
        load_layout(_write(tmp_path, "bad.toml", content))


VALID_SHAPING = """
schema_version = 1
script = "Test"
unicode_version = "17.0.0"

[joining_types]
D = ["0628-0628", "0644-0644"]
R = ["0627-0627"]
C = ["0640-0640"]

[forms]
0628 = ["FE8F", "FE90", "FE91", "FE92"]
0627 = ["FE8D", "FE8E", "", ""]

[ligatures]
"0644 0627" = ["FEFB", "FEFC", "", ""]
"""


def test_loads_shaping_table(tmp_path: Path) -> None:
    script_id, table = load_shaping(_write(tmp_path, "test.toml", VALID_SHAPING))
    assert script_id == "Test"
    assert table.unicode_version == "17.0.0"
    assert table.joining_type("\u0644") is JoiningType.DUAL
    assert table.joining_type("\u0627") is JoiningType.RIGHT
    assert table.joining_type("\u0640") is JoiningType.JOIN_CAUSING
    assert table.forms_of("\u0627") == ContextualForms("\ufe8d", "\ufe8e", None, None)
    assert table.ligature_of("\u0644\u0627") == ContextualForms("\ufefb", "\ufefc", None, None)


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        ('R = ["0627-0627"]', 'X = ["0627-0627"]', "joining type 'X'"),
        ('R = ["0627-0627"]', 'R = ["0627-0627", "0627-0627"]', "listed twice"),
        ('R = ["0627-0627"]', 'R = ["0627"]', "range"),
        ('["FE8D", "FE8E", "", ""]', '["FE8D", "FE8E"]', "four forms"),
        ('["FE8D", "FE8E", "", ""]', '["FE8D", "ZZ", "", ""]', "code point"),
        ('["FE8D", "FE8E", "", ""]', '["", "", "", ""]', "at least one form"),
        ("0627 = [", '"06Z7" = [', "code point"),
        ('["FE8D", "FE8E", "", ""]', '["FE8D", "FE8E\\n", "", ""]', "code point"),
        ('["FE8D", "FE8E", "", ""]', '["FE8D", "D800", "", ""]', "code point"),
        ('"0644 0627" = [', '"0644" = [', "two characters"),
        ('unicode_version = "17.0.0"', "", "missing key 'unicode_version'"),
    ],
)
def test_invalid_shaping_data_is_rejected(
    tmp_path: Path, original: str, replacement: str, message: str
) -> None:
    content = VALID_SHAPING.replace(original, replacement, 1)
    with pytest.raises(PackValidationError, match=message):
        load_shaping(_write(tmp_path, "test.toml", content))


def test_preshape_capability_needs_shaping_data(tmp_path: Path, script: Script) -> None:
    content = VALID_PACK.replace('["baked_repair"]', '["preshape"]')
    with pytest.raises(PackValidationError, match="'preshape' needs shaping data"):
        load_language_pack(_write(tmp_path, "pack.toml", content), {"Test": script})


def test_preshape_capability_accepts_a_script_with_shaping_data(
    tmp_path: Path, script: Script
) -> None:
    _, table = load_shaping(_write(tmp_path, "shaping.toml", VALID_SHAPING))
    shaped_script = dataclasses.replace(script, shaping=table)
    content = VALID_PACK.replace('["baked_repair"]', '["preshape"]')
    pack = load_language_pack(_write(tmp_path, "pack.toml", content), {"Test": shaped_script})
    assert pack.script.shaping is table


VALID_LETTER_ORDER = """
schema_version = 1
order = 3
word_evidence_limit = 3.0
ignored = ["-"]
word_final_letters = ["C"]
word_initial_prefix = "AB"

[folding]
D = "A"

[calibration]
intercept = 0.0
likelihood_weight = 1.0
word_final_weight = 0.5
prefix_weight = 0.25

[ngrams]
" " = -0.6
A = -0.4
B = -0.7
C = -0.9
" A" = -0.2
AB = -1
"  A" = -0.05

[backoffs]
" " = -0.3
"  " = -0.1
"""


def test_letter_order_data_is_loaded(tmp_path: Path) -> None:
    model = load_letter_order(_write(tmp_path, "letter-order.toml", VALID_LETTER_ORDER))
    assert model.order == 3
    assert model.alphabet == frozenset("ABC")
    assert model.ngrams["AB"] == -1.0
    assert model.log10_probability("  ", "A") == pytest.approx(-0.05)
    assert model.backoffs == {" ": -0.3, "  ": -0.1}
    assert model.folding == {"D": "A"}
    assert model.ignored == frozenset("-")
    assert model.word_final_letters == frozenset("C")
    assert model.word_initial_prefix == "AB"
    assert model.calibration.prefix_weight == pytest.approx(0.25)
    assert model.word_evidence_limit == pytest.approx(3.0)


@pytest.mark.parametrize(
    ("original", "replacement", "message"),
    [
        ("order = 3", 'order = "3"', "'order' must be an integer"),
        ("order = 3", "order = true", "'order' must be an integer"),
        ("order = 3", "order = 1", "order must be at least"),
        ("word_evidence_limit = 3.0", 'word_evidence_limit = "x"', "must be a number"),
        ("AB = -1", 'AB = "x"', "'ngrams' must be a table of numbers"),
        ("AB = -1", "AB = 0.5", "log probability"),
        ('D = "A"', 'D = "E"', "alphabet"),
        ('D = "A"', 'D = "AB"', "single character"),
        ('ignored = ["-"]', 'ignored = ["--"]', "single character"),
        ('word_final_letters = ["C"]', 'word_final_letters = ["CC"]', "single character"),
        ("intercept = 0.0\n", "", "missing key 'intercept'"),
        ("[backoffs]", "[backoff]", "unknown key 'backoff'"),
    ],
)
def test_invalid_letter_order_data_is_rejected(
    tmp_path: Path, original: str, replacement: str, message: str
) -> None:
    content = VALID_LETTER_ORDER.replace(original, replacement, 1)
    with pytest.raises(PackValidationError, match=message):
        load_letter_order(_write(tmp_path, "letter-order.toml", content))


def test_letter_order_capability_needs_letter_order_data(tmp_path: Path, script: Script) -> None:
    content = VALID_PACK.replace('["baked_repair"]', '["baked_repair", "letter_order"]')
    with pytest.raises(PackValidationError, match="'letter_order' needs letter-order data"):
        load_language_pack(_write(tmp_path, "pack.toml", content), {"Test": script})


def test_letter_order_data_needs_the_capability(tmp_path: Path, script: Script) -> None:
    model = load_letter_order(_write(tmp_path, "letter-order.toml", VALID_LETTER_ORDER))
    with pytest.raises(PackValidationError, match="does not declare 'letter_order'"):
        load_language_pack(
            _write(tmp_path, "pack.toml", VALID_PACK), {"Test": script}, letter_order=model
        )


def test_pack_with_letter_order_capability_carries_the_model(
    tmp_path: Path, script: Script
) -> None:
    model = load_letter_order(_write(tmp_path, "letter-order.toml", VALID_LETTER_ORDER))
    content = VALID_PACK.replace('["baked_repair"]', '["baked_repair", "letter_order"]')
    pack = load_language_pack(
        _write(tmp_path, "pack.toml", content), {"Test": script}, letter_order=model
    )
    assert pack.letter_order is model


def test_layout_with_invalid_windows_klid_is_rejected(tmp_path: Path) -> None:
    bad_layout = (
        'schema_version = 1\nid = "x"\nwindows_klid = "bad"\n'
        '[names]\nen = "X"\n[keys]\nD01 = ["q"]\n'
    )
    with pytest.raises(PackValidationError, match="windows_klid"):
        load_layout(_write(tmp_path, "bad-layout.toml", bad_layout))
