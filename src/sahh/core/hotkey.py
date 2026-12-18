"""Global hotkey descriptions, independent of any platform's key codes."""

from dataclasses import dataclass
from enum import Flag, auto
from typing import Self

from sahh.core.layout import BASE_LEVEL, KeyboardLayout, KeyStroke
from sahh.errors import InvalidHotkeyError

SEPARATOR = "+"
LETTER_KEYS = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
DIGIT_KEYS = frozenset("0123456789")
LAST_FUNCTION_KEY = 24
FUNCTION_KEYS = frozenset(f"F{number}" for number in range(1, LAST_FUNCTION_KEY + 1))
BACKQUOTE_KEY = "Backquote"
NAMED_KEYS = frozenset({BACKQUOTE_KEY})
VALID_KEYS = LETTER_KEYS | DIGIT_KEYS | FUNCTION_KEYS | NAMED_KEYS
_CANONICAL_KEYS = {key.upper(): key for key in VALID_KEYS}
# Physical ISO/IEC 9995-1 key positions for punctuation keys whose legend varies by layout.
_KEY_POSITIONS = {BACKQUOTE_KEY: "E00"}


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
        key: An uppercase letter, a digit, ``F1`` to ``F24``, or ``Backquote``.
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
        *modifier_names, raw_key = (part.strip().upper() for part in text.split(SEPARATOR))
        canonical_key = _CANONICAL_KEYS.get(raw_key)
        if canonical_key is None:
            message = f"unknown key {raw_key!r}"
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
        return cls(modifiers, canonical_key)

    def format_for_layout(self, layout: KeyboardLayout | None) -> str:
        """Format the hotkey, showing layout-dependent keys as ``layout`` types them."""
        names = [_DISPLAY_NAMES[member] for member in Modifier if member in self.modifiers]
        position = _KEY_POSITIONS.get(self.key)
        key_label = self.key
        if layout is not None and position is not None:
            mapped = layout.output(KeyStroke(position, BASE_LEVEL))
            if mapped is not None:
                key_label = mapped
        return SEPARATOR.join([*names, key_label])

    def __str__(self) -> str:
        return self.format_for_layout(None)


DEFAULT_LAYOUT_SWAP_HOTKEY = Hotkey(Modifier.CTRL, BACKQUOTE_KEY)
# Same physical key as the wrong-layout fix, so both text repairs sit on one key. Ctrl+Shift on
# it opens a new terminal in VS Code, and Ctrl+Alt+V is Paste Special in Office (docs/adr/0021).
DEFAULT_CLIPBOARD_REPAIR_HOTKEY = Hotkey(Modifier.CTRL | Modifier.ALT, BACKQUOTE_KEY)
# Keeps all three global shortcuts on physical key E00 without using Alt (which activates game
# menu bars or GNOME's window switcher) or Win (reserved by the Windows shell; docs/adr/0022).
DEFAULT_INPUT_BOX_HOTKEY = Hotkey(Modifier.CTRL | Modifier.SHIFT, BACKQUOTE_KEY)
