import logging

import pytest

from sahh.adapters.windows.clipboard import (
    HISTORY_EXCLUSION_FORMATS,
    OWN_CONTENT_FORMAT,
    RetryPolicy,
    WindowsClipboard,
)
from sahh.adapters.windows.clipboard_formats import CF_UNICODETEXT
from sahh.core.ports import ClipboardBackend
from sahh.errors import ClipboardHeldError, ClipboardUnavailableError
from tests.adapters.windows.fakes import FakeClipboardApi


class RecordingSleep:
    def __init__(self) -> None:
        self.delays: list[float] = []

    def __call__(self, delay: float) -> None:
        self.delays.append(delay)


def _clipboard(api: FakeClipboardApi, sleep: RecordingSleep | None = None) -> WindowsClipboard:
    return WindowsClipboard(api, RetryPolicy(attempts=4, delay=0.01), sleep or RecordingSleep())


def test_satisfies_the_clipboard_port() -> None:
    assert isinstance(_clipboard(FakeClipboardApi()), ClipboardBackend)


@pytest.mark.parametrize("text", ["", "plain", "مرحبا 2026", "\U0001f600", "lone \udc80 half"])
def test_written_text_reads_back_unchanged(text: str) -> None:
    clipboard = _clipboard(FakeClipboardApi())
    clipboard.write_text(text)
    assert clipboard.read_text() == text


def test_writes_utf16_with_a_terminator() -> None:
    api = FakeClipboardApi()
    _clipboard(api).write_text("ab")
    assert bytes(api.heap[api.contents[CF_UNICODETEXT]]) == b"a\x00b\x00\x00\x00"


def test_own_writes_are_tagged() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("fixed")
    assert clipboard.holds_own_text()
    assert OWN_CONTENT_FORMAT in api.formats


def test_text_from_other_applications_is_not_tagged() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("fixed")
    api.copy_from_another_application("x\x00\x00\x00".encode("latin-1"), CF_UNICODETEXT)
    assert not clipboard.holds_own_text()
    assert clipboard.read_text() == "x"


def test_reading_an_empty_clipboard_returns_none() -> None:
    api = FakeClipboardApi()
    assert _clipboard(api).read_text() is None
    assert not api.is_open


def test_reading_a_clipboard_without_data_returns_none() -> None:
    api = FakeClipboardApi()
    api.contents[CF_UNICODETEXT] = 0
    assert _clipboard(api).read_text() is None


def test_reading_stops_at_the_first_terminator() -> None:
    api = FakeClipboardApi()
    api.copy_from_another_application(b"a\x00\x00\x00c\x00\x00\x00", CF_UNICODETEXT)
    assert _clipboard(api).read_text() == "a"


def test_a_terminator_must_start_on_a_code_unit_boundary() -> None:
    api = FakeClipboardApi()
    api.copy_from_another_application(
        "\u0100\u0001".encode("utf-16-le") + b"\x00\x00", CF_UNICODETEXT
    )
    assert _clipboard(api).read_text() == "\u0100\u0001"


def test_reading_accepts_text_without_a_terminator() -> None:
    api = FakeClipboardApi()
    api.copy_from_another_application("abc".encode("utf-16-le") + b"\x00", CF_UNICODETEXT)
    assert _clipboard(api).read_text() == "abc"


def test_retries_while_another_application_holds_the_clipboard() -> None:
    api = FakeClipboardApi(busy_attempts=3)
    sleep = RecordingSleep()
    _clipboard(api, sleep).write_text("x")
    assert sleep.delays == [0.01, 0.01, 0.01]
    assert api.open_calls == 4


def test_gives_up_after_the_last_attempt() -> None:
    api = FakeClipboardApi(busy_attempts=4)
    sleep = RecordingSleep()
    with pytest.raises(ClipboardUnavailableError, match="held by another application"):
        _clipboard(api, sleep).read_text()
    assert len(sleep.delays) == 3


@pytest.mark.parametrize(
    ("setting", "message"),
    [
        ("fail_empty", "cannot be emptied"),
        ("fail_alloc", "out of memory"),
        ("fail_lock", "out of memory"),
    ],
)
def test_failed_writes_close_the_clipboard_and_leak_nothing(setting: str, message: str) -> None:
    api = FakeClipboardApi()
    setattr(api, setting, True)
    with pytest.raises(ClipboardUnavailableError, match=message):
        _clipboard(api).write_text("x")
    assert not api.is_open
    assert api.leaked_handles() == set()


def test_rejected_text_data_is_freed() -> None:
    api = FakeClipboardApi(fail_set_formats={CF_UNICODETEXT})
    with pytest.raises(ClipboardUnavailableError, match="rejected the text"):
        _clipboard(api).write_text("x")
    assert api.leaked_handles() == set()
    assert not api.is_open


def test_a_rejected_tag_keeps_the_written_text(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    api.fail_set_formats = {api.register_clipboard_format(OWN_CONTENT_FORMAT)}
    with caplog.at_level(logging.WARNING):
        clipboard.write_text("x")
    assert clipboard.read_text() == "x"
    assert not clipboard.holds_own_text()
    assert api.leaked_handles() == set()
    assert "untagged" in caplog.text


def test_a_missing_owner_window_is_an_error() -> None:
    with pytest.raises(ClipboardUnavailableError, match="owner window"):
        _clipboard(FakeClipboardApi(fail_window=True))


def test_an_unregistrable_tag_format_is_an_error() -> None:
    with pytest.raises(ClipboardUnavailableError, match="cannot register"):
        _clipboard(FakeClipboardApi(fail_register=True))


def test_close_destroys_the_owner_window() -> None:
    api = FakeClipboardApi()
    _clipboard(api).close()
    assert api.destroyed_windows == [api.owner]


@pytest.mark.parametrize(("attempts", "delay"), [(0, 0.01), (3, -1.0)])
def test_retry_policy_needs_an_attempt_and_a_non_negative_delay(
    attempts: int, delay: float
) -> None:
    with pytest.raises(ValueError, match="retry policy"):
        RetryPolicy(attempts, delay)


def test_unreadable_clipboard_memory_is_an_error() -> None:
    api = FakeClipboardApi()
    api.copy_from_another_application(b"x\x00\x00\x00", CF_UNICODETEXT)
    api.fail_lock = True
    with pytest.raises(ClipboardUnavailableError, match="cannot be read"):
        _clipboard(api).read_text()
    assert not api.is_open


def test_clear_empties_clipboard_and_reports_failure() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("temporary")
    clipboard.clear()
    assert clipboard.read_text() is None

    api.fail_empty = True
    with pytest.raises(ClipboardUnavailableError, match="cannot be emptied"):
        clipboard.clear()


def test_sequence_number_reflects_external_and_local_changes_without_opening() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    initial = clipboard.sequence_number()
    assert api.open_calls == 0

    api.copy_from_another_application(b"a\x00\x00\x00", CF_UNICODETEXT)
    after_external = clipboard.sequence_number()
    assert after_external > initial
    assert api.open_calls == 0

    clipboard.write_text("updated")
    after_write = clipboard.sequence_number()
    assert after_write > after_external


def test_held_clipboard_raises_clipboard_held_error_with_owner_pid_and_window() -> None:
    api = FakeClipboardApi(busy_attempts=4, busy_window=0x2048, busy_pid=4321)
    with pytest.raises(ClipboardHeldError, match=r"PID 4321.*0x2048") as raised:
        _clipboard(api).read_text()
    assert raised.value.owner_pid == 4321
    assert raised.value.owner_window == 0x2048

    unknown_owner_api = FakeClipboardApi(busy_attempts=4, busy_window=0, busy_pid=0)
    with pytest.raises(ClipboardHeldError) as unknown_raised:
        _clipboard(unknown_owner_api).read_text()
    assert unknown_raised.value.owner_pid is None
    assert unknown_raised.value.owner_window is None


def _data(api: FakeClipboardApi, format_name: str) -> bytes:
    return bytes(api.heap[api.contents[api.formats[format_name]]])


def test_own_writes_stay_out_of_clipboard_history_and_the_cloud() -> None:
    api = FakeClipboardApi()
    _clipboard(api).write_text("text")
    assert set(HISTORY_EXCLUSION_FORMATS) == {
        "ExcludeClipboardContentFromMonitorProcessing",
        "CanIncludeInClipboardHistory",
        "CanUploadToCloudClipboard",
    }
    for name in HISTORY_EXCLUSION_FORMATS:
        assert _data(api, name) == b"\x00\x00\x00\x00"
    assert api.leaked_handles() == set()


def test_a_rejected_history_format_keeps_the_text(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    api.fail_set_formats = {api.formats["CanIncludeInClipboardHistory"]}
    with caplog.at_level(logging.WARNING):
        clipboard.write_text("text")
    assert clipboard.read_text() == "text"
    assert "CanIncludeInClipboardHistory" in caplog.text
    assert api.leaked_handles() == set()


def test_an_unregistrable_history_format_is_skipped(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi(fail_register_names={"CanUploadToCloudClipboard"})
    with caplog.at_level(logging.WARNING):
        clipboard = _clipboard(api)
        clipboard.write_text("text")
    assert clipboard.read_text() == "text"
    assert "CanUploadToCloudClipboard" in caplog.text
    assert _data(api, "CanIncludeInClipboardHistory") == b"\x00\x00\x00\x00"


def test_clearing_writes_no_history_formats() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("text")
    clipboard.clear()
    assert api.contents == {}
