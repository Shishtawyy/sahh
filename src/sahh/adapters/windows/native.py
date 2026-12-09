"""ctypes bindings of the Win32 calls behind the Windows adapters.

The module imports on every platform so that tooling can load it; the bindings exist only on
Windows.
"""

# Annotations below name types that exist only in the ctypes stubs, such as _NamedFuncPointer;
# deferring them keeps the module importable on Windows before Python 3.14.
from __future__ import annotations

import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    from sahh.adapters.windows.input import VK_LWIN, VK_RCONTROL, VK_RMENU, VK_RWIN, KeyEvent
    from sahh.errors import InputInjectionError

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    HWND_MESSAGE = wintypes.HWND(-3)
    STATIC_WINDOW_CLASS = "STATIC"
    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEY_DOWN_BIT = 0x8000
    # These virtual keys sit on the extended part of the keyboard; without the flag the
    # system reads them as their left-hand or numeric-keypad twins.
    EXTENDED_KEYS = frozenset({VK_LWIN, VK_RWIN, VK_RCONTROL, VK_RMENU})

    def _bind(
        library: ctypes.WinDLL, name: str, restype: type, *argtypes: type
    ) -> ctypes._NamedFuncPointer:
        function = library[name]
        function.restype = restype
        function.argtypes = argtypes
        return function

    _open_clipboard = _bind(_user32, "OpenClipboard", wintypes.BOOL, wintypes.HWND)
    _close_clipboard = _bind(_user32, "CloseClipboard", wintypes.BOOL)
    _empty_clipboard = _bind(_user32, "EmptyClipboard", wintypes.BOOL)
    _is_format_available = _bind(
        _user32, "IsClipboardFormatAvailable", wintypes.BOOL, wintypes.UINT
    )
    _get_clipboard_data = _bind(_user32, "GetClipboardData", wintypes.HANDLE, wintypes.UINT)
    _set_clipboard_data = _bind(
        _user32, "SetClipboardData", wintypes.HANDLE, wintypes.UINT, wintypes.HANDLE
    )
    _register_format = _bind(_user32, "RegisterClipboardFormatW", wintypes.UINT, wintypes.LPCWSTR)
    _create_window = _bind(
        _user32,
        "CreateWindowExW",
        wintypes.HWND,
        wintypes.DWORD,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.HWND,
        wintypes.HMENU,
        wintypes.HINSTANCE,
        wintypes.LPVOID,
    )
    _destroy_window = _bind(_user32, "DestroyWindow", wintypes.BOOL, wintypes.HWND)
    _global_alloc = _bind(
        _kernel32, "GlobalAlloc", wintypes.HGLOBAL, wintypes.UINT, ctypes.c_size_t
    )
    _global_lock = _bind(_kernel32, "GlobalLock", wintypes.LPVOID, wintypes.HGLOBAL)
    _global_unlock = _bind(_kernel32, "GlobalUnlock", wintypes.BOOL, wintypes.HGLOBAL)
    _global_free = _bind(_kernel32, "GlobalFree", wintypes.HGLOBAL, wintypes.HGLOBAL)
    _global_size = _bind(_kernel32, "GlobalSize", ctypes.c_size_t, wintypes.HGLOBAL)
    _register_hot_key = _bind(
        _user32,
        "RegisterHotKey",
        wintypes.BOOL,
        wintypes.HWND,
        ctypes.c_int,
        wintypes.UINT,
        wintypes.UINT,
    )
    _unregister_hot_key = _bind(
        _user32, "UnregisterHotKey", wintypes.BOOL, wintypes.HWND, ctypes.c_int
    )
    _get_async_key_state = _bind(_user32, "GetAsyncKeyState", ctypes.c_short, ctypes.c_int)

    class _KeyboardInput(ctypes.Structure):
        _fields_ = (
            ("wVk", wintypes.WORD),
            ("wScan", wintypes.WORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        )

    class _MouseInput(ctypes.Structure):
        _fields_ = (
            ("dx", wintypes.LONG),
            ("dy", wintypes.LONG),
            ("mouseData", wintypes.DWORD),
            ("dwFlags", wintypes.DWORD),
            ("time", wintypes.DWORD),
            ("dwExtraInfo", ctypes.c_size_t),
        )

    class _InputUnion(ctypes.Union):
        # SendInput checks cbSize against the full INPUT size, which the mouse member sets.
        _fields_ = (("ki", _KeyboardInput), ("mi", _MouseInput))

    class _Input(ctypes.Structure):
        _fields_ = (("type", wintypes.DWORD), ("union", _InputUnion))

    _send_input = _bind(
        _user32, "SendInput", wintypes.UINT, wintypes.UINT, ctypes.POINTER(_Input), ctypes.c_int
    )

    def _handle(value: int | None) -> int:
        return value or 0

    class Win32ClipboardApi:
        """``ClipboardApi`` over user32 and kernel32."""

        def create_owner_window(self) -> int:
            """Create a message-only window."""
            return _handle(
                _create_window(
                    0, STATIC_WINDOW_CLASS, None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None
                )
            )

        def destroy_window(self, window: int) -> bool:
            """DestroyWindow."""
            return bool(_destroy_window(window))

        def open_clipboard(self, owner: int) -> bool:
            """OpenClipboard."""
            return bool(_open_clipboard(owner))

        def close_clipboard(self) -> bool:
            """CloseClipboard."""
            return bool(_close_clipboard())

        def empty_clipboard(self) -> bool:
            """EmptyClipboard."""
            return bool(_empty_clipboard())

        def is_clipboard_format_available(self, format_id: int) -> bool:
            """IsClipboardFormatAvailable."""
            return bool(_is_format_available(format_id))

        def get_clipboard_data(self, format_id: int) -> int:
            """GetClipboardData."""
            return _handle(_get_clipboard_data(format_id))

        def set_clipboard_data(self, format_id: int, handle: int) -> int:
            """SetClipboardData."""
            return _handle(_set_clipboard_data(format_id, handle))

        def register_clipboard_format(self, name: str) -> int:
            """RegisterClipboardFormatW."""
            return int(_register_format(name))

        def global_alloc(self, flags: int, size: int) -> int:
            """GlobalAlloc."""
            return _handle(_global_alloc(flags, size))

        def global_lock(self, handle: int) -> int:
            """GlobalLock."""
            return _handle(_global_lock(handle))

        def global_unlock(self, handle: int) -> bool:
            """GlobalUnlock."""
            return bool(_global_unlock(handle))

        def global_free(self, handle: int) -> int:
            """GlobalFree."""
            return _handle(_global_free(handle))

        def global_size(self, handle: int) -> int:
            """GlobalSize."""
            return int(_global_size(handle))

        def read_memory(self, pointer: int, size: int) -> bytes:
            """Copy ``size`` bytes from ``pointer``."""
            return ctypes.string_at(pointer, size)

        def write_memory(self, pointer: int, data: bytes) -> None:
            """Copy ``data`` to ``pointer``."""
            ctypes.memmove(pointer, data, len(data))

    class Win32HotkeyApi:
        """``HotkeyApi`` over user32, for hotkeys posted to the calling thread."""

        def register_hot_key(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool:
            """RegisterHotKey with no window."""
            return bool(_register_hot_key(None, hotkey_id, modifiers, virtual_key))

        def unregister_hot_key(self, hotkey_id: int) -> bool:
            """UnregisterHotKey with no window."""
            return bool(_unregister_hot_key(None, hotkey_id))

    class Win32InputApi:
        """``InputApi`` over user32."""

        def __init__(
            self,
            send_input: Callable[[int, ctypes.Array[_Input], int], int] = _send_input,
        ) -> None:
            self._send_input = send_input

        def send_key_events(self, events: Sequence[KeyEvent]) -> int:
            """Insert ``events`` with ``SendInput``.

            Raises:
                InputInjectionError: If fewer events are inserted than requested.
            """
            requested = len(events)
            if requested == 0:
                return 0
            inputs = (_Input * requested)(*(_keyboard_input(event) for event in events))
            # SendInput does not call SetLastError when UIPI blocks input, so any earlier
            # thread error is cleared first to avoid misreporting a stale code.
            ctypes.set_last_error(0)
            inserted = int(self._send_input(requested, inputs, ctypes.sizeof(_Input)))
            if inserted != requested:
                last_error = ctypes.get_last_error()
                raise InputInjectionError(
                    requested=requested,
                    inserted=inserted,
                    error_code=last_error or None,
                )
            return inserted

        def is_key_down(self, virtual_key: int) -> bool:
            """GetAsyncKeyState."""
            return bool(_get_async_key_state(virtual_key) & KEY_DOWN_BIT)

    def _keyboard_input(event: KeyEvent) -> _Input:
        flags = KEYEVENTF_KEYUP if event.key_up else 0
        if event.virtual_key in EXTENDED_KEYS:
            flags |= KEYEVENTF_EXTENDEDKEY
        keyboard = _KeyboardInput(
            wVk=event.virtual_key, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0
        )
        return _Input(type=INPUT_KEYBOARD, union=_InputUnion(ki=keyboard))
