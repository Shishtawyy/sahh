"""Parsing and validation of language-pack data files."""

import re
import tomllib
from collections.abc import Mapping
from importlib.resources.abc import Traversable
from typing import NoReturn

from sahh.core.language_pack import LanguagePack
from sahh.core.layout import BASE_LEVEL, KeyboardLayout, KeyStroke
from sahh.core.letter_order import LetterOrderModel, OrderCalibration
from sahh.core.script import MAX_CODEPOINT, CodepointRange, MirroredPair, Script, TextDirection
from sahh.core.shaping import ContextualForms, JoiningType, ShapingTable
from sahh.errors import (
    InvalidCodepointRangeError,
    InvalidKeyStrokeError,
    InvalidLetterOrderDataError,
    InvalidMirroredPairError,
    InvalidShapingDataError,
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
LAYOUT_KEYS = frozenset({"schema_version", "id", "names", "keys", "windows_klid"})
SHAPING_KEYS = frozenset(
    {"schema_version", "script", "unicode_version", "joining_types", "forms", "ligatures"}
)
FORM_COUNT = 4
CODE_POINT_PATTERN = re.compile(r"[0-9A-Fa-f]{4,6}")
# Surrogates are not characters and cannot stand alone in text (Unicode Standard, section 3.8).
SURROGATES = range(0xD800, 0xE000)
PRESHAPE_CAPABILITY = "preshape"
LETTER_ORDER_CAPABILITY = "letter_order"
LETTER_ORDER_KEYS = frozenset(
    {
        "schema_version",
        "order",
        "word_evidence_limit",
        "ignored",
        "word_final_letters",
        "word_initial_prefix",
        "folding",
        "calibration",
        "ngrams",
        "backoffs",
    }
)
CALIBRATION_KEYS = frozenset(
    {"intercept", "likelihood_weight", "word_final_weight", "prefix_weight"}
)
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

    def integer(self, key: str) -> int:
        value = self._value(key)
        # TOML booleans are Python bools, which are ints; neither is accepted for the other.
        if not isinstance(value, int) or isinstance(value, bool):
            self.fail(f"{key!r} must be an integer")
        return value

    def number(self, key: str) -> float:
        value = self._value(key)
        if not isinstance(value, int | float) or isinstance(value, bool):
            self.fail(f"{key!r} must be a number")
        return float(value)

    def number_table(self, key: str) -> dict[str, float]:
        value = self._value(key)
        if not isinstance(value, dict) or not all(_is_number(item) for item in value.values()):
            self.fail(f"{key!r} must be a table of numbers")
        return {name: float(item) for name, item in value.items()}

    def characters(self, key: str) -> frozenset[str]:
        items = self.text_list(key)
        if not all(len(item) == 1 for item in items):
            self.fail(f"{key!r} must list single characters")
        return frozenset(items)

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


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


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


def _parse_code_point(document: _Document, spec: str) -> str:
    if CODE_POINT_PATTERN.fullmatch(spec) is None:
        document.fail(f"malformed code point {spec!r}, expected XXXX")
    code_point = int(spec, HEXADECIMAL)
    if code_point > MAX_CODEPOINT or code_point in SURROGATES:
        document.fail(f"malformed code point {spec!r}, expected XXXX")
    return chr(code_point)


def _parse_joining_types(document: _Document) -> dict[str, JoiningType]:
    joining_types: dict[str, JoiningType] = {}
    for letter, ranges in document.text_lists("joining_types").items():
        try:
            joining_type = JoiningType(letter)
        except ValueError:
            document.fail(f"unknown joining type {letter!r}")
        for block in (_parse_range(document, spec) for spec in ranges):
            for codepoint in range(block.first, block.last + 1):
                if chr(codepoint) in joining_types:
                    document.fail(f"U+{codepoint:04X} is listed twice")
                joining_types[chr(codepoint)] = joining_type
    return joining_types


def _parse_forms(document: _Document, specs: list[str]) -> ContextualForms:
    if len(specs) != FORM_COUNT:
        document.fail("forms must list four forms: isolated, final, initial, medial")
    isolated, final, initial, medial = (
        _parse_code_point(document, spec) if spec else None for spec in specs
    )
    try:
        return ContextualForms(isolated, final, initial, medial)
    except InvalidShapingDataError as error:
        raise PackValidationError(document.source, str(error)) from error


def _parse_sequence(document: _Document, key: str) -> str:
    return "".join(_parse_code_point(document, spec) for spec in key.split())


def load_shaping(resource: Traversable) -> tuple[str, ShapingTable]:
    """Load the shaping data of a script.

    Args:
        resource: TOML file with joining types, presentation forms and ligatures.

    Returns:
        The identifier of the script the data belongs to, and the validated table.

    Raises:
        PackValidationError: If the file is unreadable or violates the schema.
    """
    document = _Document.read(resource, SHAPING_KEYS)
    forms = {
        _parse_sequence(document, key): _parse_forms(document, specs)
        for key, specs in document.text_lists("forms").items()
    }
    ligatures = {
        _parse_sequence(document, key): _parse_forms(document, specs)
        for key, specs in document.text_lists("ligatures").items()
    }
    try:
        table = ShapingTable(
            unicode_version=document.text("unicode_version"),
            joining_types=_parse_joining_types(document),
            forms=forms,
            ligatures=ligatures,
        )
    except InvalidShapingDataError as error:
        raise PackValidationError(document.source, str(error)) from error
    return document.text("script"), table


def load_letter_order(resource: Traversable) -> LetterOrderModel:
    """Load the letter-order model of a language pack.

    Args:
        resource: TOML file with n-gram statistics, folding, positional letters and calibration.

    Returns:
        The validated model.

    Raises:
        PackValidationError: If the file is unreadable or violates the schema.
    """
    document = _Document.read(resource, LETTER_ORDER_KEYS)
    calibration = document.table("calibration", CALIBRATION_KEYS)
    folding = document.text_table("folding")
    if not all(len(letter) == 1 for pair in folding.items() for letter in pair):
        document.fail("'folding' must map single characters to single characters")
    try:
        return LetterOrderModel(
            order=document.integer("order"),
            ngrams=document.number_table("ngrams"),
            backoffs=document.number_table("backoffs"),
            folding=folding,
            ignored=document.characters("ignored"),
            word_final_letters=document.characters("word_final_letters"),
            word_initial_prefix=document.text("word_initial_prefix"),
            calibration=OrderCalibration(
                intercept=calibration.number("intercept"),
                likelihood_weight=calibration.number("likelihood_weight"),
                word_final_weight=calibration.number("word_final_weight"),
                prefix_weight=calibration.number("prefix_weight"),
            ),
            word_evidence_limit=document.number("word_evidence_limit"),
        )
    except InvalidLetterOrderDataError as error:
        raise PackValidationError(document.source, str(error)) from error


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
    windows_klid = document.text("windows_klid") if document.has("windows_klid") else None
    try:
        return KeyboardLayout(
            layout_id=document.text("id"),
            names=document.text_table("names"),
            outputs=_parse_strokes(document),
            windows_klid=windows_klid,
        )
    except InvalidKeyStrokeError as error:
        raise PackValidationError(document.source, str(error)) from error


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
    letter_order: LetterOrderModel | None = None,
) -> LanguagePack:
    """Load a language pack definition.

    Args:
        resource: TOML file describing the pack.
        scripts: Known scripts keyed by identifier; the pack must reference one of them.
        layouts: Known keyboard layouts keyed by identifier, for the pack's layout swap.
        letter_order: The pack's letter-order model, read from its own file, if it has one.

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
    if PRESHAPE_CAPABILITY in capabilities and scripts[script_id].shaping is None:
        document.fail(f"capability {PRESHAPE_CAPABILITY!r} needs shaping data for {script_id!r}")
    if LETTER_ORDER_CAPABILITY in capabilities and letter_order is None:
        document.fail(f"capability {LETTER_ORDER_CAPABILITY!r} needs letter-order data")
    if LETTER_ORDER_CAPABILITY not in capabilities and letter_order is not None:
        document.fail(f"has letter-order data but does not declare {LETTER_ORDER_CAPABILITY!r}")
    return LanguagePack(
        pack_id=document.text("id"),
        names=document.text_table("names"),
        script=scripts[script_id],
        capabilities=capabilities,
        swap_layouts=_parse_swap_layouts(document, capabilities, layouts or {}),
        letter_order=letter_order,
    )
