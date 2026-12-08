"""Parsing and validation of language-pack data files."""

import re
import tomllib
from collections.abc import Mapping
from importlib.resources.abc import Traversable
from typing import NoReturn

from sahh.core.language_pack import LanguagePack
from sahh.core.layout import BASE_LEVEL, KeyboardLayout, KeyStroke
from sahh.core.script import CodepointRange, MirroredPair, Script, TextDirection
from sahh.errors import (
    InvalidCodepointRangeError,
    InvalidKeyStrokeError,
    InvalidMirroredPairError,
    PackValidationError,
)

SCHEMA_VERSION = 1
HEXADECIMAL = 16
RANGE_PATTERN = re.compile(r"^([0-9A-Fa-f]{4,6})-([0-9A-Fa-f]{4,6})$")
PAIR_LENGTH = 2

SCRIPT_KEYS = frozenset(
    {
        "schema_version",
        "id",
        "direction",
        "letter_ranges",
        "presentation_form_ranges",
        "word_ligature_ranges",
        "mirrored_pairs",
    }
)
PACK_KEYS = frozenset({"schema_version", "id", "script", "capabilities", "names", "layout_swap"})
LAYOUT_KEYS = frozenset({"schema_version", "id", "names", "keys"})
LAYOUT_SWAP_KEYS = frozenset({"layouts"})
SWAP_LAYOUT_COUNT = 2
LAYOUT_SWAP_CAPABILITY = "layout_swap"


class _Document:
    """Typed, strict access to one table of a data file."""

    def __init__(self, source: str, data: dict[str, object], allowed_keys: frozenset[str]) -> None:
        self.source = source
        self._data = data
        for key in sorted(self._data.keys() - allowed_keys):
            self.fail(f"unknown key {key!r}")

    @classmethod
    def read(cls, resource: Traversable, allowed_keys: frozenset[str]) -> "_Document":
        """Parse the top-level table of ``resource`` and check its schema version."""
        source = str(resource)
        try:
            content = resource.read_text(encoding="utf-8")
        except OSError as error:
            raise PackValidationError(source, f"cannot be read: {error}") from error
        except UnicodeDecodeError as error:
            raise PackValidationError(source, f"is not valid UTF-8: {error}") from error
        try:
            data = tomllib.loads(content)
        except tomllib.TOMLDecodeError as error:
            raise PackValidationError(source, f"unreadable TOML: {error}") from error
        document = cls(source, data, allowed_keys)
        if data.get("schema_version") != SCHEMA_VERSION:
            document.fail(f"schema_version must be {SCHEMA_VERSION}")
        return document

    def fail(self, detail: str) -> NoReturn:
        raise PackValidationError(self.source, detail)

    def _value(self, key: str) -> object:
        if key not in self._data:
            self.fail(f"missing key {key!r}")
        return self._data[key]

    def has(self, key: str) -> bool:
        return key in self._data

    def table(self, key: str, allowed_keys: frozenset[str]) -> "_Document":
        value = self._value(key)
        if not isinstance(value, dict):
            self.fail(f"{key!r} must be a table")
        return _Document(self.source, value, allowed_keys)

    def text_lists(self, key: str) -> dict[str, list[str]]:
        value = self._value(key)
        if not isinstance(value, dict):
            self.fail(f"{key!r} must be a table of string lists")
        return {name: self._nested(value).text_list(name) for name in value}

    def _nested(self, data: dict[str, object]) -> "_Document":
        return _Document(self.source, data, frozenset(data))

    def text(self, key: str) -> str:
        value = self._value(key)
        if not isinstance(value, str) or not value:
            self.fail(f"{key!r} must be a non-empty string")
        return value

    def text_list(self, key: str) -> list[str]:
        value = self._value(key)
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            self.fail(f"{key!r} must be a list of strings")
        return list(value)

    def text_table(self, key: str) -> dict[str, str]:
        value = self._value(key)
        if not isinstance(value, dict) or not all(isinstance(item, str) for item in value.values()):
            self.fail(f"{key!r} must be a table of strings")
        return dict(value)

    def text_pairs(self, key: str) -> list[tuple[str, str]]:
        value = self._value(key)
        if not isinstance(value, list):
            self.fail(f"{key!r} must be a list of two-string lists")
        return [self._text_pair(key, item) for item in value]

    def _text_pair(self, key: str, item: object) -> tuple[str, str]:
        if not isinstance(item, list) or len(item) != PAIR_LENGTH:
            self.fail(f"{key!r} must be a list of two-string lists")
        first, second = item
        if not isinstance(first, str) or not isinstance(second, str):
            self.fail(f"{key!r} must be a list of two-string lists")
        return first, second


def _parse_range(document: _Document, spec: str) -> CodepointRange:
    match = RANGE_PATTERN.match(spec)
    if match is None:
        document.fail(f"malformed range {spec!r}, expected XXXX-YYYY")
    try:
        return CodepointRange(int(match[1], HEXADECIMAL), int(match[2], HEXADECIMAL))
    except InvalidCodepointRangeError as error:
        raise PackValidationError(document.source, str(error)) from error


def _parse_ranges(document: _Document, key: str) -> tuple[CodepointRange, ...]:
    return tuple(_parse_range(document, spec) for spec in document.text_list(key))


def _parse_direction(document: _Document) -> TextDirection:
    value = document.text("direction")
    try:
        return TextDirection(value)
    except ValueError as error:
        raise PackValidationError(document.source, f"invalid direction {value!r}") from error


def _parse_mirrored_pairs(document: _Document) -> tuple[MirroredPair, ...]:
    try:
        return tuple(
            MirroredPair(opening, closing)
            for opening, closing in document.text_pairs("mirrored_pairs")
        )
    except InvalidMirroredPairError as error:
        raise PackValidationError(document.source, f"invalid mirrored pair: {error}") from error


def load_script(resource: Traversable) -> Script:
    """Load a script definition.

    Args:
        resource: TOML file describing the script.

    Returns:
        The validated script.

    Raises:
        PackValidationError: If the file is unreadable or violates the schema.
    """
    document = _Document.read(resource, SCRIPT_KEYS)
    return Script(
        script_id=document.text("id"),
        direction=_parse_direction(document),
        letter_ranges=_parse_ranges(document, "letter_ranges"),
        presentation_form_ranges=_parse_ranges(document, "presentation_form_ranges"),
        word_ligature_ranges=_parse_ranges(document, "word_ligature_ranges"),
        mirrored_pairs=_parse_mirrored_pairs(document),
    )


def _parse_strokes(document: _Document) -> dict[KeyStroke, str]:
    outputs: dict[KeyStroke, str] = {}
    try:
        for position, levels in document.text_lists("keys").items():
            if not levels:
                document.fail(f"key {position!r} must list at least one output")
            for level, text in enumerate(levels, start=BASE_LEVEL):
                outputs[KeyStroke(position, level)] = text
        KeyboardLayout("validation", {}, outputs)
    except InvalidKeyStrokeError as error:
        raise PackValidationError(document.source, str(error)) from error
    return outputs


def load_layout(resource: Traversable) -> KeyboardLayout:
    """Load a keyboard layout definition.

    Args:
        resource: TOML file mapping ISO/IEC 9995-1 key positions to the text of each level.

    Returns:
        The validated layout.

    Raises:
        PackValidationError: If the file is unreadable or violates the schema.
    """
    document = _Document.read(resource, LAYOUT_KEYS)
    return KeyboardLayout(
        layout_id=document.text("id"),
        names=document.text_table("names"),
        outputs=_parse_strokes(document),
    )


def _parse_swap_layouts(
    document: _Document, capabilities: frozenset[str], layouts: Mapping[str, KeyboardLayout]
) -> tuple[KeyboardLayout, KeyboardLayout] | None:
    # The capability makes the registry offer the fixer and the table configures it, so either
    # one alone leaves a pack that loads but cannot be used.
    declared = LAYOUT_SWAP_CAPABILITY in capabilities
    if not document.has("layout_swap"):
        if declared:
            document.fail(f"capability {LAYOUT_SWAP_CAPABILITY!r} needs a [layout_swap] table")
        return None
    table = document.table("layout_swap", LAYOUT_SWAP_KEYS)
    if not declared:
        document.fail(f"[layout_swap] table needs the capability {LAYOUT_SWAP_CAPABILITY!r}")
    layout_ids = table.text_list("layouts")
    if len(set(layout_ids)) != SWAP_LAYOUT_COUNT or len(layout_ids) != SWAP_LAYOUT_COUNT:
        document.fail("layout_swap must name two different layouts")
    for layout_id in layout_ids:
        if layout_id not in layouts:
            document.fail(f"unknown layout {layout_id!r}")
    first, second = layout_ids
    return layouts[first], layouts[second]


def load_language_pack(
    resource: Traversable,
    scripts: Mapping[str, Script],
    layouts: Mapping[str, KeyboardLayout] | None = None,
) -> LanguagePack:
    """Load a language pack definition.

    Args:
        resource: TOML file describing the pack.
        scripts: Known scripts keyed by identifier; the pack must reference one of them.
        layouts: Known keyboard layouts keyed by identifier, for the pack's layout swap.

    Returns:
        The validated language pack.

    Raises:
        PackValidationError: If the file is unreadable, violates the schema, or references an
            unknown script or layout.
    """
    document = _Document.read(resource, PACK_KEYS)
    script_id = document.text("script")
    if script_id not in scripts:
        document.fail(f"unknown script {script_id!r}")
    capabilities = frozenset(document.text_list("capabilities"))
    return LanguagePack(
        pack_id=document.text("id"),
        names=document.text_table("names"),
        script=scripts[script_id],
        capabilities=capabilities,
        swap_layouts=_parse_swap_layouts(document, capabilities, layouts or {}),
    )
