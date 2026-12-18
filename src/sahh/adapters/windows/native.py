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
    from collections.abc import Callable, Mapping, Sequence

    from winrt.windows.applicationmodel import StartupTask

if sys.platform == "win32":
    import ctypes
    import threading
    import winreg
    from ctypes import wintypes

    from sahh.adapters.windows.input import VK_LWIN, VK_RCONTROL, VK_RMENU, VK_RWIN, KeyEvent
    from sahh.adapters.windows.startup import StartupTaskState
    from sahh.errors import InputInjectionError

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    HWND_MESSAGE = wintypes.HWND(-3)
    STATIC_WINDOW_CLASS = "STATIC"
    INPUT_KEYBOARD = 1
    KEYEVENTF_EXTENDEDKEY = 0x0001
    KEYEVENTF_KEYUP = 0x0002
    KEY_DOWN_BIT = 0x8000
    WM_HOTKEY = 0x0312
    WM_CLIPBOARDUPDATE = 0x031D
    WM_INPUTLANGCHANGEREQUEST = 0x0050
    HEXADECIMAL = 16
    KLID_LENGTH = 8
    # RegisterClipboardFormat accepts names of up to 255 characters.
    MAX_FORMAT_NAME_LENGTH = 255
    KEYBOARD_LAYOUTS_REG_PATH = r"SYSTEM\CurrentControlSet\Control\Keyboard Layouts"
    LAYOUT_ID_VALUE_NAME = "Layout Id"
    RUN_KEY_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
    ERROR_SUCCESS = 0
    ERROR_INSUFFICIENT_BUFFER = 122
    # Long enough for Windows to answer on a loaded machine, short enough not to hold the start.
    STARTUP_TASK_TIMEOUT_SECONDS = 10.0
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
    _enum_clipboard_formats = _bind(_user32, "EnumClipboardFormats", wintypes.UINT, wintypes.UINT)
    _get_clipboard_format_name = _bind(
        _user32,
        "GetClipboardFormatNameW",
        ctypes.c_int,
        wintypes.UINT,
        wintypes.LPWSTR,
        ctypes.c_int,
    )
    _register_format = _bind(_user32, "RegisterClipboardFormatW", wintypes.UINT, wintypes.LPCWSTR)
    _get_clipboard_sequence_number = _bind(_user32, "GetClipboardSequenceNumber", wintypes.DWORD)
    _get_open_clipboard_window = _bind(_user32, "GetOpenClipboardWindow", wintypes.HWND)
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
    _add_clipboard_format_listener = _bind(
        _user32, "AddClipboardFormatListener", wintypes.BOOL, wintypes.HWND
    )
    _remove_clipboard_format_listener = _bind(
        _user32, "RemoveClipboardFormatListener", wintypes.BOOL, wintypes.HWND
    )
    _global_alloc = _bind(
        _kernel32, "GlobalAlloc", wintypes.HGLOBAL, wintypes.UINT, ctypes.c_size_t
    )
    _global_lock = _bind(_kernel32, "GlobalLock", wintypes.LPVOID, wintypes.HGLOBAL)
    _global_unlock = _bind(_kernel32, "GlobalUnlock", wintypes.BOOL, wintypes.HGLOBAL)
    _global_free = _bind(_kernel32, "GlobalFree", wintypes.HGLOBAL, wintypes.HGLOBAL)
    _global_size = _bind(_kernel32, "GlobalSize", ctypes.c_size_t, wintypes.HGLOBAL)
    _get_current_package_full_name = _bind(
        _kernel32,
        "GetCurrentPackageFullName",
        wintypes.LONG,
        ctypes.POINTER(wintypes.UINT),
        wintypes.LPWSTR,
    )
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
    _get_foreground_window = _bind(_user32, "GetForegroundWindow", wintypes.HWND)
    _set_foreground_window = _bind(_user32, "SetForegroundWindow", wintypes.BOOL, wintypes.HWND)
    _get_window_thread_process_id = _bind(
        _user32,
        "GetWindowThreadProcessId",
        wintypes.DWORD,
        wintypes.HWND,
        ctypes.POINTER(wintypes.DWORD),
    )
    _post_message = _bind(
        _user32,
        "PostMessageW",
        wintypes.BOOL,
        wintypes.HWND,
        wintypes.UINT,
        wintypes.WPARAM,
        wintypes.LPARAM,
    )
    _get_keyboard_layout = _bind(_user32, "GetKeyboardLayout", wintypes.HKL, wintypes.DWORD)
    _get_keyboard_layout_list = _bind(
        _user32, "GetKeyboardLayoutList", ctypes.c_int, ctypes.c_int, ctypes.POINTER(wintypes.HKL)
    )

    class _Point(ctypes.Structure):
        _fields_ = (("x", wintypes.LONG), ("y", wintypes.LONG))

    class _Rect(ctypes.Structure):
        _fields_ = (
            ("left", wintypes.LONG),
            ("top", wintypes.LONG),
            ("right", wintypes.LONG),
            ("bottom", wintypes.LONG),
        )

    class _GuiThreadInfo(ctypes.Structure):
        _fields_ = (
            ("cbSize", wintypes.DWORD),
            ("flags", wintypes.DWORD),
            ("hwndActive", wintypes.HWND),
            ("hwndFocus", wintypes.HWND),
            ("hwndCapture", wintypes.HWND),
            ("hwndMenuOwner", wintypes.HWND),
            ("hwndMoveSize", wintypes.HWND),
            ("hwndCaret", wintypes.HWND),
            ("rcCaret", _Rect),
        )

    _get_gui_thread_info = _bind(
        _user32, "GetGUIThreadInfo", wintypes.BOOL, wintypes.DWORD, ctypes.POINTER(_GuiThreadInfo)
    )

    class _Msg(ctypes.Structure):
        _fields_ = (
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", _Point),
        )

    QS_SENDMESSAGE = 0x0040
    PM_NOREMOVE = 0x0000
    # PeekMessage takes queue-status flags shifted into its high word.
    PM_QS_SENDMESSAGE = QS_SENDMESSAGE << 16
    _msg_wait_for_multiple_objects_ex = _bind(
        _user32,
        "MsgWaitForMultipleObjectsEx",
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
    )
    _peek_message = _bind(
        _user32,
        "PeekMessageW",
        wintypes.BOOL,
        ctypes.POINTER(_Msg),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    )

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

        def enum_clipboard_formats(self, previous: int) -> int:
            """EnumClipboardFormats."""
            return int(_enum_clipboard_formats(previous))

        def get_clipboard_format_name(self, format_id: int) -> str | None:
            """GetClipboardFormatNameW; predefined formats have no name."""
            buffer = ctypes.create_unicode_buffer(MAX_FORMAT_NAME_LENGTH + 1)
            length = _get_clipboard_format_name(format_id, buffer, len(buffer))
            return buffer.value if length else None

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

        def get_clipboard_sequence_number(self) -> int:
            """GetClipboardSequenceNumber."""
            return int(_get_clipboard_sequence_number())

        def get_open_clipboard_window(self) -> int:
            """GetOpenClipboardWindow."""
            return _handle(_get_open_clipboard_window())

        def get_window_process_id(self, window: int) -> int:
            """GetWindowThreadProcessId process identifier."""
            if window == 0:
                return 0
            process_id = wintypes.DWORD(0)
            _get_window_thread_process_id(window, ctypes.byref(process_id))
            return int(process_id.value)

    class Win32ClipboardListenerApi:
        """``ClipboardListenerApi`` over user32."""

        def create_listener_window(self) -> int:
            """Create a message-only window."""
            return _handle(
                _create_window(
                    0, STATIC_WINDOW_CLASS, None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, None, None
                )
            )

        def destroy_window(self, window: int) -> bool:
            """DestroyWindow."""
            return bool(_destroy_window(window))

        def add_clipboard_format_listener(self, window: int) -> bool:
            """AddClipboardFormatListener."""
            return bool(_add_clipboard_format_listener(window))

        def remove_clipboard_format_listener(self, window: int) -> bool:
            """RemoveClipboardFormatListener."""
            return bool(_remove_clipboard_format_listener(window))

        def register_clipboard_format(self, name: str) -> int:
            """RegisterClipboardFormatW."""
            return int(_register_format(name))

        def is_clipboard_format_available(self, format_id: int) -> bool:
            """IsClipboardFormatAvailable."""
            return bool(_is_format_available(format_id))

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

        def send_key_events(self, events: Sequence[KeyEvent]) -> None:
            """Insert ``events`` with ``SendInput``.

            Raises:
                InputInjectionError: If fewer events are inserted than requested.
            """
            requested = len(events)
            if requested == 0:
                return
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

        def is_key_down(self, virtual_key: int) -> bool:
            """GetAsyncKeyState."""
            return bool(_get_async_key_state(virtual_key) & KEY_DOWN_BIT)

    class Win32LayoutApi:
        """``LayoutSwitchApi`` over user32 and the Windows keyboard-layouts registry."""

        def keyboard_layout_handles(self) -> tuple[int, ...]:
            """GetKeyboardLayoutList."""
            count = int(_get_keyboard_layout_list(0, None))
            if count <= 0:
                return ()
            buffer = (wintypes.HKL * count)()
            written = int(_get_keyboard_layout_list(count, buffer))
            return tuple(_handle(buffer[index]) for index in range(max(0, written)))

        def foreground_layout_handle(self) -> int:
            """GetKeyboardLayout for the focused or foreground window's thread."""
            window = resolve_focused_window(_handle(_get_foreground_window()))
            thread_id = int(_get_window_thread_process_id(window, None)) if window else 0
            return _handle(_get_keyboard_layout(thread_id))

        def foreground_window(self) -> int:
            """Return the focused child window on the foreground thread, or GetForegroundWindow."""
            return resolve_focused_window(_handle(_get_foreground_window()))

        def post_input_language_change_request(self, window: int, layout_handle: int) -> bool:
            """PostMessageW with ``WM_INPUTLANGCHANGEREQUEST``, the HKL in ``lParam``."""
            # PostMessageW treats a NULL window handle as PostThreadMessageW to the calling
            # thread rather than failing, so an absent window must be rejected first.
            if window == 0:
                return False
            return bool(_post_message(window, WM_INPUTLANGCHANGEREQUEST, 0, layout_handle))

        def variant_klids_by_layout_id(self) -> Mapping[int, str]:
            r"""Read ``Layout Id`` entries from ``HKLM\...\Keyboard Layouts``."""
            mapping: dict[int, str] = {}
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, KEYBOARD_LAYOUTS_REG_PATH) as root:
                    subkey_count, _, _ = winreg.QueryInfoKey(root)
                    for index in range(subkey_count):
                        klid = winreg.EnumKey(root, index)
                        if len(klid) != KLID_LENGTH:
                            continue
                        layout_id = _read_layout_id(root, klid)
                        if layout_id is not None:
                            mapping[layout_id] = klid.lower()
            except OSError:
                return mapping
            return mapping

    def _read_layout_id(root: winreg.HKEYType, klid: str) -> int | None:
        try:
            with winreg.OpenKey(root, klid) as subkey:
                raw, _ = winreg.QueryValueEx(subkey, LAYOUT_ID_VALUE_NAME)
        except OSError:
            return None
        if not isinstance(raw, str):
            return None
        try:
            return int(raw, HEXADECIMAL)
        except ValueError:
            return None

    class Win32RunKeyApi:
        """``RunKeyApi`` over the Run key of ``HKEY_CURRENT_USER``."""

        def read_value(self, name: str) -> str | None:
            """Return the string value ``name``, or ``None`` if it is missing or not a string."""
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_QUERY_VALUE
                ) as key:
                    data, _ = winreg.QueryValueEx(key, name)
            except FileNotFoundError:
                return None
            return data if isinstance(data, str) else None

        def write_value(self, name: str, data: str) -> None:
            """Create or replace the string value ``name``."""
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.SetValueEx(key, name, 0, winreg.REG_SZ, data)

        def delete_value(self, name: str) -> None:
            """Delete the value ``name``; nothing happens if it is missing."""
            try:
                with winreg.OpenKey(
                    winreg.HKEY_CURRENT_USER, RUN_KEY_PATH, 0, winreg.KEY_SET_VALUE
                ) as key:
                    winreg.DeleteValue(key, name)
            except FileNotFoundError:
                return

    class Win32PackageIdentityApi:
        """``PackageIdentityApi`` over kernel32."""

        def current_package_full_name(self) -> str | None:
            """Return the full name of this process's package, or ``None`` without one."""
            length = wintypes.UINT(0)
            # The first call only measures; a packaged process reports a short buffer.
            status = _get_current_package_full_name(ctypes.byref(length), None)
            if status != ERROR_INSUFFICIENT_BUFFER:
                return None
            buffer = ctypes.create_unicode_buffer(length.value)
            status = _get_current_package_full_name(ctypes.byref(length), buffer)
            return buffer.value if status == ERROR_SUCCESS else None

    class WinRtStartupTaskApi:
        """``StartupTaskApi`` over ``Windows.ApplicationModel.StartupTask`` through PyWinRT.

        Each call runs on a short-lived thread in the multithreaded apartment: blocking on a
        WinRT operation from the single-threaded apartment of the Qt thread is not supported.
        """

        def __init__(
            self, task_id: str, timeout_seconds: float = STARTUP_TASK_TIMEOUT_SECONDS
        ) -> None:
            """Bind the task named ``task_id`` in the package manifest."""
            self._task_id = task_id
            self._timeout_seconds = timeout_seconds

        def state(self) -> StartupTaskState:
            """Return the current state of the task."""
            return StartupTaskState(self._call(lambda task: int(task.state)))

        def request_enable(self) -> StartupTaskState:
            """Ask Windows to enable the task and return its state afterwards."""
            return StartupTaskState(self._call(lambda task: int(task.request_enable_async().get())))

        def disable(self) -> None:
            """Disable the task."""

            def disable(task: StartupTask) -> int:
                task.disable()
                return int(StartupTaskState.DISABLED)

            self._call(disable)

        def _call(self, action: Callable[[StartupTask], int]) -> int:
            results: list[int] = []
            failures: list[OSError] = []

            def work() -> None:
                # Imported here so that only a packaged run loads the WinRT runtime.
                from winrt.runtime import (  # noqa: PLC0415
                    ApartmentType,
                    init_apartment,
                    uninit_apartment,
                )
                from winrt.windows.applicationmodel import StartupTask  # noqa: PLC0415

                init_apartment(ApartmentType.MULTI_THREADED)
                try:
                    # WinRT hands back null for an id the manifest does not declare.
                    task: StartupTask | None = StartupTask.get_async(self._task_id).get()
                    if task is None:
                        message = f"the package declares no startup task {self._task_id!r}"
                        raise FileNotFoundError(message)
                    results.append(action(task))
                except OSError as error:
                    failures.append(error)
                finally:
                    uninit_apartment()

            worker = threading.Thread(target=work, name="sahh-startup-task", daemon=True)
            worker.start()
            worker.join(self._timeout_seconds)
            if worker.is_alive():
                message = f"the startup task did not answer within {self._timeout_seconds} s"
                raise TimeoutError(message)
            if failures:
                raise failures[0]
            return results[0]

    class Win32FocusApi:
        """``FocusApi`` over user32."""

        def get_foreground_window(self) -> int:
            """GetForegroundWindow."""
            return _handle(_get_foreground_window())

        def set_foreground_window(self, window: int) -> bool:
            """SetForegroundWindow."""
            return bool(_set_foreground_window(window))

    class Win32MessageWaitApi:
        """``MessageWaitApi`` over user32."""

        def wait_for_sent_message(self, timeout_milliseconds: int) -> None:
            """MsgWaitForMultipleObjectsEx with no handles, waking on ``QS_SENDMESSAGE``."""
            _msg_wait_for_multiple_objects_ex(0, None, timeout_milliseconds, QS_SENDMESSAGE, 0)

        def dispatch_sent_messages(self) -> None:
            """PeekMessageW delivers pending sent messages; ``PM_NOREMOVE`` keeps posted ones."""
            message = _Msg()
            _peek_message(ctypes.byref(message), None, 0, 0, PM_NOREMOVE | PM_QS_SENDMESSAGE)

    def resolve_focused_window(foreground: int) -> int:
        """Return the focused control on ``foreground``'s thread, or ``foreground`` itself."""
        if foreground == 0:
            return 0
        thread_id = int(_get_window_thread_process_id(foreground, None))
        if thread_id == 0:
            return foreground
        info = _GuiThreadInfo(cbSize=ctypes.sizeof(_GuiThreadInfo))
        if _get_gui_thread_info(thread_id, ctypes.byref(info)):
            return _handle(info.hwndFocus) or _handle(info.hwndActive) or foreground
        return foreground

    def extract_wm_hotkey_id(message_address: int) -> int | None:
        """Return ``wParam`` if ``message_address`` points to a Win32 ``WM_HOTKEY`` ``MSG``."""
        if message_address == 0:
            return None
        msg = _Msg.from_address(message_address)
        if int(msg.message) == WM_HOTKEY:
            return int(msg.wParam)
        return None

    def extract_clipboard_update_window(message_address: int) -> int | None:
        """Return ``hwnd`` if ``message_address`` points to a ``WM_CLIPBOARDUPDATE`` ``MSG``."""
        if message_address == 0:
            return None
        msg = _Msg.from_address(message_address)
        if int(msg.message) == WM_CLIPBOARDUPDATE:
            return _handle(msg.hwnd)
        return None

    def build_native_msg_buffer(
        message_id: int, w_param: int, window: int = 0
    ) -> tuple[object, int]:
        """Allocate an in-memory ``MSG`` structure for testing the message extractors."""
        msg = _Msg(
            hwnd=window or None,
            message=message_id,
            wParam=w_param,
            lParam=0,
            time=0,
            pt=_Point(0, 0),
        )
        return msg, ctypes.addressof(msg)

    def _keyboard_input(event: KeyEvent) -> _Input:
        flags = KEYEVENTF_KEYUP if event.key_up else 0
        if event.virtual_key in EXTENDED_KEYS:
            flags |= KEYEVENTF_EXTENDEDKEY
        keyboard = _KeyboardInput(
            wVk=event.virtual_key, wScan=0, dwFlags=flags, time=0, dwExtraInfo=0
        )
        return _Input(type=INPUT_KEYBOARD, union=_InputUnion(ki=keyboard))
