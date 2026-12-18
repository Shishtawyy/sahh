"""Tests of the ctypes bindings against the real Win32 API, run by the Windows CI job.

The tests exist only on Windows, where the bindings do; elsewhere the module defines none.
"""

import sys

if sys.platform == "win32":
    import ctypes
    import struct
    import threading
    import time
    import uuid
    from collections.abc import Iterator, Sequence
    from ctypes import wintypes

    import pytest
    from _pytest.outcomes import Skipped

    from sahh.adapters.windows.clipboard import GMEM_MOVEABLE, WindowsClipboard
    from sahh.adapters.windows.clipboard_formats import CF_DIB, CF_HDROP, CF_UNICODETEXT
    from sahh.adapters.windows.clipboard_watcher import WindowsClipboardWatcher
    from sahh.adapters.windows.hotkey import (
        MOD_ALT,
        MOD_CONTROL,
        MOD_NOREPEAT,
        MOD_SHIFT,
        MOD_WIN,
    )
    from sahh.adapters.windows.input import UNASSIGNED_KEY, VK_LSHIFT, VK_RCONTROL, KeyEvent
    from sahh.adapters.windows.native import (
        WM_CLIPBOARDUPDATE,
        WM_HOTKEY,
        Win32ClipboardApi,
        Win32ClipboardListenerApi,
        Win32FocusApi,
        Win32HotkeyApi,
        Win32InputApi,
        Win32LayoutApi,
        Win32MessageWaitApi,
        Win32PackageIdentityApi,
        Win32RunKeyApi,
        WinRtStartupTaskApi,
        build_native_msg_buffer,
        extract_clipboard_update_window,
        extract_wm_hotkey_id,
        resolve_focused_window,
    )
    from sahh.adapters.windows.startup import STARTUP_TASK_ID
    from sahh.adapters.windows.waiting import SentMessagePumpingSleeper
    from sahh.errors import InputInjectionError

    VK_F24 = 0x87
    UNLIKELY_MODIFIERS = MOD_CONTROL | MOD_ALT | MOD_SHIFT | MOD_WIN | MOD_NOREPEAT
    TEST_HOTKEY_ID = 0xBEEF
    ERROR_ACCESS_DENIED = 5
    ERROR_INVALID_PARAMETER = 87

    @pytest.fixture
    def clipboard() -> Iterator[WindowsClipboard]:
        adapter = WindowsClipboard(Win32ClipboardApi())
        yield adapter
        adapter.close()

    BITMAP_INFO_HEADER = struct.pack("<IiiHHIIiiII", 40, 1, 1, 1, 24, 0, 4, 0, 0, 0, 0)
    ONE_PIXEL_DIB = BITMAP_INFO_HEADER + b"\x10\x20\x30\x00"
    DROP_FILES_HEADER = struct.pack("<IiiII", 20, 0, 0, 0, 1)
    FILE_LIST = DROP_FILES_HEADER + "C:\\sahh-test.txt\0\0".encode("utf-16-le")

    def _put_on_clipboard(*formats: tuple[int, bytes]) -> None:
        api = Win32ClipboardApi()
        owner = api.create_owner_window()
        assert owner
        try:
            assert api.open_clipboard(owner)
            try:
                assert api.empty_clipboard()
                for format_id, data in formats:
                    handle = api.global_alloc(GMEM_MOVEABLE, len(data))
                    assert handle
                    api.write_memory(api.global_lock(handle), data)
                    api.global_unlock(handle)
                    assert api.set_clipboard_data(format_id, handle)
            finally:
                api.close_clipboard()
        finally:
            api.destroy_window(owner)

    def _clipboard_prefix(format_id: int, length: int) -> bytes | None:
        api = Win32ClipboardApi()
        assert api.open_clipboard(0)
        try:
            handle = api.get_clipboard_data(format_id)
            if not handle:
                return None
            pointer = api.global_lock(handle)
            try:
                return api.read_memory(pointer, length)
            finally:
                api.global_unlock(handle)
        finally:
            api.close_clipboard()

    def test_clipboard_snapshot_restores_an_image_and_a_file_list(
        clipboard: WindowsClipboard,
    ) -> None:
        _put_on_clipboard((CF_DIB, ONE_PIXEL_DIB), (CF_HDROP, FILE_LIST))
        snapshot = clipboard.snapshot()
        clipboard.write_text("converted text")
        assert _clipboard_prefix(CF_DIB, len(ONE_PIXEL_DIB)) is None

        clipboard.restore(snapshot)

        # GlobalSize may round the size up, so only the bytes the source wrote are compared.
        assert _clipboard_prefix(CF_DIB, len(ONE_PIXEL_DIB)) == ONE_PIXEL_DIB
        assert _clipboard_prefix(CF_HDROP, len(FILE_LIST)) == FILE_LIST
        assert clipboard.holds_own_text()

    def test_clipboard_snapshot_of_an_empty_clipboard_restores_as_empty(
        clipboard: WindowsClipboard,
    ) -> None:
        clipboard.clear()
        snapshot = clipboard.snapshot()
        clipboard.write_text("converted text")

        clipboard.restore(snapshot)

        assert snapshot.is_empty
        assert clipboard.read_text() is None
        assert not clipboard.holds_own_text()

    def test_clipboard_round_trips_unicode_text(clipboard: WindowsClipboard) -> None:
        before = clipboard.sequence_number()
        text = "مرحبا \U0001f600 sahh"
        clipboard.write_text(text)
        assert clipboard.sequence_number() != before
        assert clipboard.read_text() == text
        assert clipboard.holds_own_text()

        api = Win32ClipboardApi()
        open_window = api.get_open_clipboard_window()
        assert isinstance(open_window, int)
        assert api.get_window_process_id(0) == 0

    def test_hotkey_bindings_register_and_release() -> None:
        api = Win32HotkeyApi()
        if api.register_hot_key(TEST_HOTKEY_ID, UNLIKELY_MODIFIERS, VK_F24):
            assert api.unregister_hot_key(TEST_HOTKEY_ID)
        assert not api.unregister_hot_key(TEST_HOTKEY_ID)

    def _send_or_skip_when_session_blocks_input(
        api: Win32InputApi, events: Sequence[KeyEvent]
    ) -> None:
        try:
            api.send_key_events(events)
        except InputInjectionError as error:
            if error.inserted == 0:
                pytest.skip(f"synthetic input is blocked in this session: {error}")
            raise

    def test_input_bindings_send_a_full_input_structure() -> None:
        api = Win32InputApi()
        assert isinstance(api.is_key_down(VK_LSHIFT), bool)
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        _send_or_skip_when_session_blocks_input(api, events)

    def test_win32_input_api_succeeds_when_all_events_are_inserted() -> None:
        recorded_counts: list[int] = []

        def fake_send_input(count: int, _inputs: object, size: int) -> int:
            assert size > 0
            recorded_counts.append(count)
            return count

        api = Win32InputApi(send_input=fake_send_input)
        events = [KeyEvent(VK_RCONTROL, key_up=False), KeyEvent(VK_RCONTROL, key_up=True)]
        api.send_key_events(events)
        assert recorded_counts == [2]

    def test_win32_input_api_sends_nothing_for_empty_events() -> None:
        calls: list[int] = []

        def record_call(count: int, _inputs: object, _size: int) -> int:
            calls.append(count)
            return count

        api = Win32InputApi(send_input=record_call)
        api.send_key_events(())
        assert calls == []

    def test_win32_input_api_raises_on_zero_insertion_without_error_code() -> None:
        def fake_uipi_block(_count: int, _inputs: object, _size: int) -> int:
            return 0

        # A stale thread error from an earlier Win32 call must not be misreported when
        # SendInput leaves LastError untouched, as UIPI blocking does.
        ctypes.set_last_error(ERROR_INVALID_PARAMETER)
        api = Win32InputApi(send_input=fake_uipi_block)
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        with pytest.raises(
            InputInjectionError,
            match=r"possibly by an elevated window.*inserted 0 of 2 events",
        ) as raised:
            api.send_key_events(events)
        assert raised.value.requested == 2
        assert raised.value.inserted == 0
        assert raised.value.error_code is None

    def test_win32_input_api_raises_on_zero_insertion_with_win32_error_code() -> None:
        def fake_denied(_count: int, _inputs: object, _size: int) -> int:
            ctypes.set_last_error(ERROR_ACCESS_DENIED)
            return 0

        api = Win32InputApi(send_input=fake_denied)
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        with pytest.raises(InputInjectionError, match=r"inserted 0 of 2 events.*5") as raised:
            api.send_key_events(events)
        assert raised.value.requested == 2
        assert raised.value.inserted == 0
        assert raised.value.error_code == ERROR_ACCESS_DENIED

    def test_win32_input_api_raises_on_partial_insertion_with_counts_and_error_code() -> None:
        def fake_partial(_count: int, _inputs: object, _size: int) -> int:
            ctypes.set_last_error(ERROR_ACCESS_DENIED)
            return 1

        api = Win32InputApi(send_input=fake_partial)
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        with pytest.raises(InputInjectionError, match=r"inserted 1 of 2 events.*5") as raised:
            api.send_key_events(events)
        assert raised.value.requested == 2
        assert raised.value.inserted == 1
        assert raised.value.error_code == ERROR_ACCESS_DENIED

    def test_session_helper_never_skips_or_passes_on_partial_insertion() -> None:
        events = [KeyEvent(UNASSIGNED_KEY, key_up=False), KeyEvent(UNASSIGNED_KEY, key_up=True)]
        partial_api = Win32InputApi(send_input=lambda _count, _inputs, _size: 1)
        with pytest.raises(InputInjectionError) as raised:
            _send_or_skip_when_session_blocks_input(partial_api, events)
        assert raised.value.inserted == 1

        blocked_api = Win32InputApi(send_input=lambda _count, _inputs, _size: 0)
        with pytest.raises(Skipped, match="synthetic input is blocked"):
            _send_or_skip_when_session_blocks_input(blocked_api, events)

        allowed_api = Win32InputApi(send_input=lambda count, _inputs, _size: count)
        _send_or_skip_when_session_blocks_input(allowed_api, events)

    def test_layout_and_focus_bindings_query_win32() -> None:
        layout_api = Win32LayoutApi()
        handles = layout_api.keyboard_layout_handles()
        assert len(handles) >= 1
        assert isinstance(layout_api.foreground_layout_handle(), int)
        variants = layout_api.variant_klids_by_layout_id()
        assert isinstance(variants, dict)
        assert isinstance(layout_api.foreground_window(), int)
        # A request to no window is rejected without posting a thread message to Sahh itself.
        assert not layout_api.post_input_language_change_request(0, handles[0])

        clipboard_api = Win32ClipboardApi()
        owner_window = clipboard_api.create_owner_window()
        assert owner_window != 0
        try:
            assert resolve_focused_window(0) == 0
            assert resolve_focused_window(owner_window) != 0
            assert layout_api.post_input_language_change_request(owner_window, handles[0])
            assert layout_api.post_input_language_change_request(owner_window, 0xFFFFFFFFF0280C01)
        finally:
            clipboard_api.destroy_window(owner_window)

        focus_api = Win32FocusApi()
        foreground = focus_api.get_foreground_window()
        assert isinstance(foreground, int)
        assert isinstance(focus_api.set_foreground_window(foreground), bool)

    def test_extract_wm_hotkey_id_decodes_win32_msg_structure() -> None:
        assert extract_wm_hotkey_id(0) is None
        hotkey_buf, hotkey_addr = build_native_msg_buffer(WM_HOTKEY, 7)
        assert hotkey_buf is not None
        assert extract_wm_hotkey_id(hotkey_addr) == 7

        other_buf, other_addr = build_native_msg_buffer(0x0010, 7)
        assert other_buf is not None
        assert extract_wm_hotkey_id(other_addr) is None

    def test_the_clipboard_owner_answers_another_thread_while_sleeping(
        clipboard: WindowsClipboard,
    ) -> None:
        # EmptyClipboard sends WM_DESTROYCLIPBOARD to the owner and waits for the reply, which
        # is the copy that stalled after a conversion left Sahh owning the clipboard.
        sleep_seconds = 1.0
        clipboard.write_text("owned by this thread")
        emptied_after: list[float] = []

        def empty_from_another_thread() -> None:
            api = Win32ClipboardApi()
            started = time.monotonic()
            if api.open_clipboard(0):
                try:
                    api.empty_clipboard()
                finally:
                    api.close_clipboard()
            emptied_after.append(time.monotonic() - started)

        worker = threading.Thread(target=empty_from_another_thread)
        worker.start()
        SentMessagePumpingSleeper(Win32MessageWaitApi()).sleep(sleep_seconds)
        worker.join(timeout=sleep_seconds)

        assert emptied_after
        assert emptied_after[0] < sleep_seconds / 2

    PM_REMOVE = 0x0001
    UPDATE_TIMEOUT_SECONDS = 2.0
    _peek_message = ctypes.WinDLL("user32", use_last_error=True).PeekMessageW
    _peek_message.restype = wintypes.BOOL
    _peek_message.argtypes = (
        ctypes.POINTER(wintypes.MSG),
        wintypes.HWND,
        wintypes.UINT,
        wintypes.UINT,
        wintypes.UINT,
    )

    def _dispatch_clipboard_updates(watcher: WindowsClipboardWatcher) -> bool:
        """Take this thread's queued WM_CLIPBOARDUPDATE messages, as the Qt event loop does."""
        deadline = time.monotonic() + UPDATE_TIMEOUT_SECONDS
        message = wintypes.MSG()
        while time.monotonic() < deadline:
            if _peek_message(
                ctypes.byref(message), None, WM_CLIPBOARDUPDATE, WM_CLIPBOARDUPDATE, PM_REMOVE
            ):
                window = extract_clipboard_update_window(ctypes.addressof(message))
                return window is not None and watcher.dispatch(window)
            time.sleep(0.01)
        return False

    def test_a_clipboard_change_is_posted_to_the_listener_window() -> None:
        changes: list[int] = []
        watcher = WindowsClipboardWatcher(Win32ClipboardListenerApi())
        watcher.start(lambda: changes.append(1))
        try:
            _put_on_clipboard((CF_UNICODETEXT, "listener test\0".encode("utf-16-le")))
            assert _dispatch_clipboard_updates(watcher)
        finally:
            watcher.stop()
        assert changes == [1]

    def test_content_marked_private_is_not_reported(clipboard: WindowsClipboard) -> None:
        # Sahh's own writes carry ExcludeClipboardContentFromMonitorProcessing.
        changes: list[int] = []
        watcher = WindowsClipboardWatcher(Win32ClipboardListenerApi())
        watcher.start(lambda: changes.append(1))
        try:
            clipboard.write_text("written by Sahh")
            assert _dispatch_clipboard_updates(watcher)
        finally:
            watcher.stop()
        assert changes == []

    def test_extract_clipboard_update_window_decodes_win32_msg_structure() -> None:
        assert extract_clipboard_update_window(0) is None
        update_buf, update_addr = build_native_msg_buffer(WM_CLIPBOARDUPDATE, 0, window=0x1234)
        assert update_buf is not None
        assert extract_clipboard_update_window(update_addr) == 0x1234

        hotkey_buf, hotkey_addr = build_native_msg_buffer(WM_HOTKEY, 7)
        assert hotkey_buf is not None
        assert extract_clipboard_update_window(hotkey_addr) is None

    def test_the_run_key_round_trips_a_value_and_forgets_it() -> None:
        # A throwaway name keeps the user's real startup entry out of the test.
        name = f"SahhTest-{uuid.uuid4().hex}"
        api = Win32RunKeyApi()
        command = r'"C:\Test Folder\sahh-tray.exe"'
        try:
            assert api.read_value(name) is None
            api.write_value(name, command)
            assert api.read_value(name) == command
            api.delete_value(name)
            assert api.read_value(name) is None
        finally:
            api.delete_value(name)

    def test_deleting_a_missing_run_value_is_not_an_error() -> None:
        Win32RunKeyApi().delete_value(f"SahhTest-{uuid.uuid4().hex}")

    def test_a_test_process_has_no_package_identity() -> None:
        assert Win32PackageIdentityApi().current_package_full_name() is None

    def test_the_startup_task_needs_package_identity() -> None:
        # Outside a package Windows has no manifest to find the task in, and refuses.
        with pytest.raises(OSError):  # noqa: PT011
            WinRtStartupTaskApi(STARTUP_TASK_ID).state()
