"""Synthesized copy and paste shortcuts through SendInput."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from sahh.errors import InputInjectionError

VK_CONTROL = 0x11
VK_C = 0x43
VK_V = 0x56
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

    def send_key_events(self, events: Sequence[KeyEvent]) -> int:
        """SendInput; return the number of events inserted.

        Raises:
            InputInjectionError: If fewer events are inserted than requested.
        """
        ...

    def is_key_down(self, virtual_key: int) -> bool:
        """GetAsyncKeyState; return whether the key is held now."""
        ...


class WindowsInputInjector:
    """Sends Ctrl+C and Ctrl+V to the focused window.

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

    def _send_shortcut(self, virtual_key: int) -> None:
        events = [
            *self._release_held_modifiers(),
            KeyEvent(VK_CONTROL, key_up=False),
            KeyEvent(virtual_key, key_up=False),
            KeyEvent(virtual_key, key_up=True),
            KeyEvent(VK_CONTROL, key_up=True),
        ]
        # UIPI drops input aimed at a window of higher integrity, such as an elevated one.
        inserted = self._api.send_key_events(events)
        if inserted != len(events):
            raise InputInjectionError(requested=len(events), inserted=inserted)

    def _release_held_modifiers(self) -> list[KeyEvent]:
        held = [key for key in HELD_MODIFIERS if self._api.is_key_down(key)]
        mask = [] if MENU_KEYS.isdisjoint(held) else _tap(UNASSIGNED_KEY)
        return [*mask, *(KeyEvent(key, key_up=True) for key in held)]


def _tap(virtual_key: int) -> list[KeyEvent]:
    return [KeyEvent(virtual_key, key_up=False), KeyEvent(virtual_key, key_up=True)]
