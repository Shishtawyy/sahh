"""Keyboard-layout model populated from language-pack data."""

import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from sahh.errors import InvalidKeyStrokeError

# ISO/IEC 9995-1 names alphanumeric keys by row (A at the bottom to E at the top) and column,
# which identifies a physical key independently of any operating system's key codes.
KEY_POSITION_PATTERN = re.compile(r"^[A-E](0[0-9]|1[0-4])$")
WINDOWS_KLID_PATTERN = re.compile(r"^[0-9A-Fa-f]{8}$")
BASE_LEVEL = 1
SHIFT_LEVEL = 2


@dataclass(frozen=True, slots=True, order=True)
class KeyStroke:
    """One physical key pressed at one shift level.

    Attributes:
        position: ISO/IEC 9995-1 key position, for example ``D01``.
        level: 1 for the base level, 2 with Shift.
    """

    position: str
    level: int

    def __post_init__(self) -> None:
        if not KEY_POSITION_PATTERN.match(self.position):
            message = f"invalid key position {self.position!r}"
            raise InvalidKeyStrokeError(message)
        if self.level not in (BASE_LEVEL, SHIFT_LEVEL):
            message = f"invalid level {self.level} for key {self.position}"
            raise InvalidKeyStrokeError(message)


@dataclass(frozen=True, slots=True)
class KeyboardLayout:
    """Characters that each key stroke of a keyboard layout produces.

    Attributes:
        layout_id: Stable identifier of the layout.
        names: Display names keyed by BCP 47 language tag.
        outputs: Text produced by each mapped key stroke; one stroke may produce several
            code points, such as a ligature key.
    """

    layout_id: str
    names: Mapping[str, str]
    outputs: Mapping[KeyStroke, str]
    windows_klid: str | None = None

    def __post_init__(self) -> None:
        if self.windows_klid is not None:
            if not WINDOWS_KLID_PATTERN.match(self.windows_klid):
                message = f"invalid windows_klid {self.windows_klid!r}, expected 8 hex digits"
                raise InvalidKeyStrokeError(message)
            object.__setattr__(self, "windows_klid", self.windows_klid.lower())
        for stroke, text in self.outputs.items():
            if not text:
                message = f"empty output for key {stroke.position} level {stroke.level}"
                raise InvalidKeyStrokeError(message)
        # Frozen dataclasses do not freeze mutable containers handed to them.
        object.__setattr__(self, "names", MappingProxyType(dict(self.names)))
        object.__setattr__(self, "outputs", MappingProxyType(dict(sorted(self.outputs.items()))))

    def output(self, stroke: KeyStroke) -> str | None:
        """Return the text ``stroke`` produces, or None if the layout leaves it unmapped."""
        return self.outputs.get(stroke)

    def items(self) -> Iterator[tuple[KeyStroke, str]]:
        """Yield every mapped stroke with its output, ordered by position, then level."""
        yield from self.outputs.items()

    def name_in(self, language: str) -> str:
        """Return the display name in ``language``, or the layout identifier if absent."""
        return self.names.get(language, self.layout_id)
