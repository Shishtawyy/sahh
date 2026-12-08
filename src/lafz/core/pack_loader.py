"""Parsing and validation of language-pack data files."""

import re
import tomllib
from collections.abc import Mapping
from importlib.resources.abc import Traversable
from typing import NoReturn

from lafz.core.language_pack import LanguagePack
from lafz.core.script import CodepointRange, MirroredPair, Script, TextDirection
from lafz.errors import InvalidCodepointRangeError, InvalidMirroredPairError, PackValidationError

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
PACK_KEYS = frozenset({"schema_version", "id", "script", "capabilities", "names"})


class _Document:
    """Typed, strict access to the top-level table of one data file."""

    def __init__(self, resource: Traversable, allowed_keys: frozenset[str]) -> None:
        self.source = str(resource)
        try:
            content = resource.read_text(encoding="utf-8")
        except OSError as error:
            raise PackValidationError(self.source, f"cannot be read: {error}") from error
        except UnicodeDecodeError as error:
            raise PackValidationError(self.source, f"is not valid UTF-8: {error}") from error
        try:
            self._data = tomllib.loads(content)
        except tomllib.TOMLDecodeError as error:
            raise PackValidationError(self.source, f"unreadable TOML: {error}") from error
        for key in sorted(self._data.keys() - allowed_keys):
            self.fail(f"unknown key {key!r}")
        if self._data.get("schema_version") != SCHEMA_VERSION:
            self.fail(f"schema_version must be {SCHEMA_VERSION}")

    def fail(self, detail: str) -> NoReturn:
        raise PackValidationError(self.source, detail)

    def _value(self, key: str) -> object:
        if key not in self._data:
            self.fail(f"missing key {key!r}")
        return self._data[key]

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
    document = _Document(resource, SCRIPT_KEYS)
    return Script(
        script_id=document.text("id"),
        direction=_parse_direction(document),
        letter_ranges=_parse_ranges(document, "letter_ranges"),
        presentation_form_ranges=_parse_ranges(document, "presentation_form_ranges"),
        word_ligature_ranges=_parse_ranges(document, "word_ligature_ranges"),
        mirrored_pairs=_parse_mirrored_pairs(document),
    )


def load_language_pack(resource: Traversable, scripts: Mapping[str, Script]) -> LanguagePack:
    """Load a language pack definition.

    Args:
        resource: TOML file describing the pack.
        scripts: Known scripts keyed by identifier; the pack must reference one of them.

    Returns:
        The validated language pack.

    Raises:
        PackValidationError: If the file is unreadable, violates the schema, or references an
            unknown script.
    """
    document = _Document(resource, PACK_KEYS)
    script_id = document.text("script")
    if script_id not in scripts:
        document.fail(f"unknown script {script_id!r}")
    return LanguagePack(
        pack_id=document.text("id"),
        names=document.text_table("names"),
        script=scripts[script_id],
        capabilities=frozenset(document.text_list("capabilities")),
    )
