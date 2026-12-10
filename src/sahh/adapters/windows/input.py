"""Synthesized copy and paste shortcuts through SendInput, and physical key state."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from sahh.adapters.windows.hotkey import hotkey_virtual_key
from sahh.core.caret import CaretDirection
from sahh.core.hotkey import Hotkey, Modifier

VK_SHIFT = 0x10
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_C = 0x43
VK_V = 0x56
VK_LEFT = 0x25
VK_RIGHT = 0x27
VK_LSHIFT = 0xA0
VK_RSHIFT = 0xA1
VK_LCONTROL = 0xA2
VK_RCONTROL = 0xA3
VK_LMENU = 0xA4
VK_RMENU = 0xA5
VK_LWIN = 0x5B
VK_RWIN = 0x5C
# A virtual-key code with no assignment. Pressed before Alt or Win is released, it makes the
# release no longer a lone tap, so neither the menu bar nor the Start menu opens.
UNASSIGNED_KEY = 0xE8
HELD_MODIFIERS = (
    VK_LWIN,
    VK_RWIN,
    VK_LMENU,
    VK_RMENU,
    VK_LSHIFT,
    VK_RSHIFT,
    VK_LCONTROL,
    VK_RCONTROL,
)
MENU_KEYS = frozenset({VK_LWIN, VK_RWIN, VK_LMENU, VK_RMENU})
ARROW_KEYS = {CaretDirection.LEFT: VK_LEFT, CaretDirection.RIGHT: VK_RIGHT}
# Both the generic and left/right virtual-key codes are checked so callers and doubles using
# either representation report the modifier consistently.
MODIFIER_KEYS = {
    Modifier.CTRL: (VK_CONTROL, VK_LCONTROL, VK_RCONTROL),
    Modifier.ALT: (VK_MENU, VK_LMENU, VK_RMENU),
    Modifier.SHIFT: (VK_SHIFT, VK_LSHIFT, VK_RSHIFT),
    Modifier.WIN: (VK_LWIN, VK_RWIN),
}


@dataclass(frozen=True, slots=True)
class KeyEvent:
    """One synthesized key transition.

    Attributes:
        virtual_key: Win32 virtual-key code.
        key_up: Whether the key is released rather than pressed.
    """

    virtual_key: int
    key_up: bool


class InputApi(Protocol):
    """The Win32 keyboard calls the input adapter needs."""

    def send_key_events(self, events: Sequence[KeyEvent]) -> None:
        """SendInput; insert every event in ``events``.

        Raises:
            InputInjectionError: If fewer events are inserted than requested.
        """
        ...

    def is_key_down(self, virtual_key: int) -> bool:
        """GetAsyncKeyState; return whether the key is held now."""
        ...


class WindowsInputInjector:
    """Sends Ctrl+C, Ctrl+V and Shift with arrow keys to the focused window.

    The user usually still holds the modifiers of the hotkey that triggered the action. Those
    keys are released first; otherwise the window would receive Ctrl+Alt+V instead of Ctrl+V.
    """

    def __init__(self, api: InputApi) -> None:
        """Create an injector.

        Args:
            api: Win32 keyboard functions.
        """
        self._api = api

    def copy(self) -> None:
        """Send Ctrl+C.

        Raises:
            InputInjectionError: If the system blocks the input.
        """
        self._send_shortcut(VK_C)

    def paste(self) -> None:
        """Send Ctrl+V.

        Raises:
            InputInjectionError: If the system blocks the input.
        """
        self._send_shortcut(VK_V)

    def extend_selection(self, direction: CaretDirection, steps: int) -> None:
        """Press Shift with the arrow key of ``direction`` ``steps`` times.

        Raises:
            InputInjectionError: If the system blocks the input.
        """
        if steps <= 0:
            return
        events = [
            *self._release_held_modifiers(),
            KeyEvent(VK_SHIFT, key_up=False),
            *(_tap(ARROW_KEYS[direction]) * steps),
            KeyEvent(VK_SHIFT, key_up=True),
        ]
        self._api.send_key_events(events)

    def _send_shortcut(self, virtual_key: int) -> None:
        events = [
            *self._release_held_modifiers(),
            KeyEvent(VK_CONTROL, key_up=False),
            KeyEvent(virtual_key, key_up=False),
            KeyEvent(virtual_key, key_up=True),
            KeyEvent(VK_CONTROL, key_up=True),
        ]
        self._api.send_key_events(events)

    def _release_held_modifiers(self) -> list[KeyEvent]:
        held = [key for key in HELD_MODIFIERS if self._api.is_key_down(key)]
        mask = [] if MENU_KEYS.isdisjoint(held) else _tap(UNASSIGNED_KEY)
        return [*mask, *(KeyEvent(key, key_up=True) for key in held)]


def _tap(virtual_key: int) -> list[KeyEvent]:
    return [KeyEvent(virtual_key, key_up=False), KeyEvent(virtual_key, key_up=True)]


class WindowsKeyStateReader:
    """``KeyStateReader`` over ``GetAsyncKeyState``."""

    def __init__(self, api: InputApi) -> None:
        """Create a reader.

        Args:
            api: Win32 keyboard functions.
        """
        self._api = api

    def held_keys(self, hotkey: Hotkey) -> tuple[str, ...]:
        """Return the names of the modifiers and key of ``hotkey`` held down now."""
        held = [
            _modifier_name(modifier)
            for modifier, virtual_keys in MODIFIER_KEYS.items()
            if modifier in hotkey.modifiers and any(map(self._api.is_key_down, virtual_keys))
        ]
        if self._api.is_key_down(hotkey_virtual_key(hotkey)):
            held.append(hotkey.key)
        return tuple(held)


def _modifier_name(modifier: Modifier) -> str:
    return (modifier.name or "").title()
