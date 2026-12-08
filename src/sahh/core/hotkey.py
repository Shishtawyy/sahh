"""Global hotkey descriptions, independent of any platform's key codes."""

from dataclasses import dataclass
from enum import Flag, auto
from typing import Self

from sahh.errors import InvalidHotkeyError

SEPARATOR = "+"
LETTER_KEYS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
DIGIT_KEYS = frozenset("0123456789")
LAST_FUNCTION_KEY = 24
FUNCTION_KEYS = frozenset(f"F{number}" for number in range(1, LAST_FUNCTION_KEY + 1))
VALID_KEYS = LETTER_KEYS | DIGIT_KEYS | FUNCTION_KEYS


class Modifier(Flag):
    """Modifier keys, declared in the order hotkeys are written."""

    CTRL = auto()
    ALT = auto()
    SHIFT = auto()
    WIN = auto()


_DISPLAY_NAMES = {member: name.title() for name, member in Modifier.__members__.items()}


@dataclass(frozen=True, slots=True)
class Hotkey:
    """A key pressed together with one or more modifiers.

    A modifier is required because a global hotkey on a bare key would take that key away
    from every application.

    Attributes:
        modifiers: The modifier keys held down.
        key: An uppercase letter, a digit, or a function key from ``F1`` to ``F24``.
    """

    modifiers: Modifier
    key: str

    def __post_init__(self) -> None:
        if self.key not in VALID_KEYS:
            message = f"unknown key {self.key!r}"
            raise InvalidHotkeyError(message)
        if not self.modifiers:
            message = "a hotkey needs at least one modifier"
            raise InvalidHotkeyError(message)

    @classmethod
    def parse(cls, text: str) -> Self:
        """Parse a description such as ``Ctrl+Alt+L``, ignoring case and spaces.

        Raises:
            InvalidHotkeyError: If the description names an unknown key or modifier, repeats
                a modifier, or has no modifier.
        """
        *modifier_names, key = (part.strip().upper() for part in text.split(SEPARATOR))
        if key not in VALID_KEYS:
            message = f"unknown key {key!r}"
            raise InvalidHotkeyError(message)
        modifiers = Modifier(0)
        for name in modifier_names:
            if name not in Modifier.__members__:
                message = f"unknown modifier {name!r}"
                raise InvalidHotkeyError(message)
            if Modifier[name] in modifiers:
                message = f"hotkey repeats modifier {name!r}"
                raise InvalidHotkeyError(message)
            modifiers |= Modifier[name]
        return cls(modifiers, key)

    def __str__(self) -> str:
        names = [_DISPLAY_NAMES[member] for member in Modifier if member in self.modifiers]
        return SEPARATOR.join([*names, self.key])
