"""Global hotkeys through RegisterHotKey."""

import logging
from collections.abc import Callable
from typing import Protocol

from sahh.core.hotkey import BACKQUOTE_KEY, DIGIT_KEYS, LETTER_KEYS, Hotkey, Modifier
from sahh.errors import HotkeyRegistrationError

logger = logging.getLogger(__name__)

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
# Without MOD_NOREPEAT a held hotkey sends WM_HOTKEY repeatedly and would run a fix again
# on its own output.
MOD_NOREPEAT = 0x4000
VK_F1 = 0x70
VK_OEM_3 = 0xC0
FUNCTION_KEY_PREFIX = "F"
_NAMED_VIRTUAL_KEYS = {BACKQUOTE_KEY: VK_OEM_3}
_MODIFIER_FLAGS = {
    Modifier.CTRL: MOD_CONTROL,
    Modifier.ALT: MOD_ALT,
    Modifier.SHIFT: MOD_SHIFT,
    Modifier.WIN: MOD_WIN,
}


class HotkeyApi(Protocol):
    """The Win32 hotkey calls, for hotkeys owned by the calling thread."""

    def register_hot_key(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool:
        """RegisterHotKey with no window."""
        ...

    def unregister_hot_key(self, hotkey_id: int) -> bool:
        """UnregisterHotKey with no window."""
        ...


class WindowsHotkeyBackend:
    """Registers hotkeys and routes the thread's WM_HOTKEY messages to their callbacks."""

    def __init__(self, api: HotkeyApi) -> None:
        """Create a backend with no hotkeys registered.

        Args:
            api: Win32 hotkey functions.
        """
        self._api = api
        self._ids: dict[Hotkey, int] = {}
        self._callbacks: dict[int, Callable[[], None]] = {}
        self._next_id = 1

    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
        """Call ``callback`` whenever ``hotkey`` is pressed.

        Raises:
            HotkeyRegistrationError: If the hotkey is already registered here or is in use
                by another application.
        """
        if hotkey in self._ids:
            message = f"{hotkey} is already registered"
            raise HotkeyRegistrationError(message)
        hotkey_id = self._next_id
        self._next_id += 1
        if not self._api.register_hot_key(
            hotkey_id, _modifier_flags(hotkey), hotkey_virtual_key(hotkey)
        ):
            message = f"{hotkey} is in use by another application"
            raise HotkeyRegistrationError(message)
        self._ids[hotkey] = hotkey_id
        self._callbacks[hotkey_id] = callback

    def unregister(self, hotkey: Hotkey) -> None:
        """Release ``hotkey``; releasing an unregistered hotkey does nothing."""
        hotkey_id = self._ids.pop(hotkey, None)
        if hotkey_id is None:
            return
        del self._callbacks[hotkey_id]
        self._api.unregister_hot_key(hotkey_id)

    def dispatch(self, hotkey_id: int) -> None:
        """Run the callback of the hotkey a WM_HOTKEY message names.

        Args:
            hotkey_id: The message's ``wParam``.
        """
        callback = self._callbacks.get(hotkey_id)
        if callback is None:
            logger.debug("ignored WM_HOTKEY for unknown id %d", hotkey_id)
            return
        callback()


def _modifier_flags(hotkey: Hotkey) -> int:
    flags = MOD_NOREPEAT
    for modifier, flag in _MODIFIER_FLAGS.items():
        if modifier in hotkey.modifiers:
            flags |= flag
    return flags


def hotkey_virtual_key(hotkey: Hotkey) -> int:
    """Return the Win32 virtual-key code of the non-modifier key of ``hotkey``."""
    # Virtual-key codes of letters and digits equal their ASCII codes; F1 to F24 are
    # consecutive from VK_F1; OEM punctuation keys map by physical key name.
    named = _NAMED_VIRTUAL_KEYS.get(hotkey.key)
    if named is not None:
        return named
    if hotkey.key in LETTER_KEYS or hotkey.key in DIGIT_KEYS:
        return ord(hotkey.key)
    return VK_F1 + int(hotkey.key.removeprefix(FUNCTION_KEY_PREFIX)) - 1
