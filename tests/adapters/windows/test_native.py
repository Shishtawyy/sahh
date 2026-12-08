"""Tests of the ctypes bindings against the real Win32 API, run by the Windows CI job.

The tests exist only on Windows, where the bindings do; elsewhere the module defines none.
"""

import sys

if sys.platform == "win32":
    from collections.abc import Iterator

    import pytest

    from lafz.adapters.windows.clipboard import WindowsClipboard
    from lafz.adapters.windows.hotkey import (
        MOD_ALT,
        MOD_CONTROL,
        MOD_NOREPEAT,
        MOD_SHIFT,
        MOD_WIN,
    )
    from lafz.adapters.windows.input import UNASSIGNED_KEY, VK_LSHIFT, KeyEvent
    from lafz.adapters.windows.native import Win32ClipboardApi, Win32HotkeyApi, Win32InputApi

    VK_F24 = 0x87
    UNLIKELY_MODIFIERS = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_WIN | MOD_NOREPEAT
    TEST_HOTKEY_ID = 0xBEEF

    @pytest.fixture
    def clipboard() -> Iterator[WindowsClipboard]:
        adapter = WindowsClipboard(Win32ClipboardApi())
        yield adapter
        adapter.close()

    def test_clipboard_round_trips_unicode_text(clipboard: WindowsClipboard) -> None:
        text = "مرحبا \U0001f600 lafz"
        clipboard.write_text(text)
        assert clipboard.read_text() == text
        assert clipboard.holds_own_text()

    def test_hotkey_bindings_register_and_release() -> None:
        api = Win32HotkeyApi()
        if api.register_hot_key(TEST_HOTKEY_ID, UNLIKELY_MODIFIERS, VK_F24):
            assert api.unregister_hot_key(TEST_HOTKEY_ID)
        assert not api.unregister_hot_key(TEST_HOTKEY_ID)

    def test_input_bindings_send_a_full_input_structure() -> None:
        api = Win32InputApi()
        assert isinstance(api.is_key_down(VK_LSHIFT), bool)
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        assert api.send_key_events(events) == len(events)
