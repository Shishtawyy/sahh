import logging
import string

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.adapters.windows.clipboard import (
    DEFAULT_SNAPSHOT_LIMIT_BYTES,
    HISTORY_EXCLUSION_FORMATS,
    OWN_CONTENT_FORMAT,
    RetryPolicy,
    WindowsClipboard,
)
from sahh.adapters.windows.clipboard_formats import (
    CF_DIB,
    CF_DIBV5,
    CF_HDROP,
    CF_LOCALE,
    CF_OEMTEXT,
    CF_TEXT,
    CF_UNICODETEXT,
    unrestorable_name_reason,
)
from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
from sahh.errors import ClipboardHeldError, ClipboardUnavailableError
from tests.adapters.windows.fakes import FakeClipboardApi

LOGGER_NAME = "sahh.adapters.windows.clipboard"
TEXT_BYTES = "مرحبا".encode("utf-16-le") + b"\x00\x00"
DIB_BYTES = b"\x28\x00\x00\x00" + bytes(range(36))
FILE_LIST_BYTES = b"\x14\x00\x00\x00" + bytes(16) + "C:\\a.txt".encode("utf-16-le") + bytes(4)
CF_BITMAP = 2
CF_METAFILEPICT = 3
CF_PALETTE = 9
CF_ENHMETAFILE = 14
CF_OWNERDISPLAY = 0x80
GARBAGE_HANDLE = 0x7FFF_0000
PRIVATE_FORMAT = 0x205
GDI_OBJECT_FORMAT = 0x305
MEBIBYTE = 1024 * 1024


class NoSleep:
    def __call__(self, delay: float) -> None:
        del delay


class CopyRecordingApi(FakeClipboardApi):
    """Records how many bytes are copied out of global memory."""

    def __init__(self) -> None:
        super().__init__()
        self.copied_sizes: list[int] = []

    def read_memory(self, pointer: int, size: int) -> bytes:
        self.copied_sizes.append(size)
        return super().read_memory(pointer, size)


def _clipboard(
    api: FakeClipboardApi, limit: int = DEFAULT_SNAPSHOT_LIMIT_BYTES
) -> WindowsClipboard:
    return WindowsClipboard(
        api, RetryPolicy(attempts=3, delay=0.0), NoSleep(), snapshot_limit_bytes=limit
    )


def _hold(api: FakeClipboardApi, *formats: tuple[int, bytes]) -> None:
    api.copy_formats_from_another_application(*formats)


def _entries(snapshot: ClipboardSnapshot) -> list[tuple[int, str | None, bytes]]:
    return [(entry.format_id, entry.format_name, entry.data) for entry in snapshot.entries]


def test_the_default_limit_is_64_mebibytes() -> None:
    assert DEFAULT_SNAPSHOT_LIMIT_BYTES == 64 * MEBIBYTE


def test_every_format_is_copied_with_its_name_in_the_order_it_was_offered() -> None:
    api = FakeClipboardApi()
    png = api.register_clipboard_format("PNG")
    _hold(api, (CF_UNICODETEXT, TEXT_BYTES), (png, b"\x89PNG"), (CF_DIB, DIB_BYTES))

    snapshot = _clipboard(api).snapshot()

    assert _entries(snapshot) == [
        (CF_UNICODETEXT, None, TEXT_BYTES),
        (png, "PNG", b"\x89PNG"),
        (CF_DIB, None, DIB_BYTES),
    ]
    assert not api.is_open
    assert api.leaked_handles() == set()


def test_an_empty_clipboard_snapshots_as_empty() -> None:
    api = FakeClipboardApi()
    assert _clipboard(api).snapshot().is_empty
    assert not api.is_open


def test_an_empty_snapshot_empties_the_clipboard_without_tagging_it() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("temporary")

    clipboard.restore(ClipboardSnapshot())

    assert api.contents == {}
    assert not clipboard.holds_own_text()
    assert not api.is_open


def test_an_image_and_a_file_list_survive_a_round_trip() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES), (CF_HDROP, FILE_LIST_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()

    clipboard.write_text("the converted text")
    clipboard.restore(snapshot)

    assert api.data_of(CF_DIB) == DIB_BYTES
    assert api.data_of(CF_HDROP) == FILE_LIST_BYTES
    assert clipboard.read_text() is None
    assert api.leaked_handles() == set()
    assert not api.is_open


def test_the_text_of_a_clipboard_is_restored_as_text() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_UNICODETEXT, TEXT_BYTES), (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()
    clipboard.clear()

    clipboard.restore(snapshot)

    assert clipboard.read_text() == "مرحبا"


def test_formats_are_restored_in_their_original_order_before_the_tags() -> None:
    api = FakeClipboardApi()
    png = api.register_clipboard_format("PNG")
    _hold(api, (CF_HDROP, FILE_LIST_BYTES), (png, b"\x89PNG"), (CF_UNICODETEXT, TEXT_BYTES))
    clipboard = _clipboard(api)

    clipboard.restore(clipboard.snapshot())

    assert list(api.contents)[:3] == [CF_HDROP, png, CF_UNICODETEXT]


def test_a_restore_is_tagged_and_kept_out_of_clipboard_history() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)

    clipboard.restore(clipboard.snapshot())

    assert clipboard.holds_own_text()
    for name in HISTORY_EXCLUSION_FORMATS:
        assert api.data_of(api.formats[name]) == b"\x00\x00\x00\x00"
    assert api.data_of(api.formats[OWN_CONTENT_FORMAT]) == b"\x01"


def test_the_tag_and_history_formats_of_earlier_writes_are_not_copied() -> None:
    api = FakeClipboardApi()
    clipboard = _clipboard(api)
    clipboard.write_text("written by Sahh")

    snapshot = clipboard.snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_UNICODETEXT]
    clipboard.restore(snapshot)
    assert sorted(api.contents) == sorted(
        [CF_UNICODETEXT, api.formats[OWN_CONTENT_FORMAT]]
        + [api.formats[name] for name in HISTORY_EXCLUSION_FORMATS]
    )


def test_formats_that_are_not_global_memory_are_skipped_without_touching_their_handles(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    garbage = {
        CF_BITMAP: GARBAGE_HANDLE,
        CF_PALETTE: GARBAGE_HANDLE,
        CF_METAFILEPICT: GARBAGE_HANDLE,
        CF_ENHMETAFILE: GARBAGE_HANDLE,
        CF_OWNERDISPLAY: 0,
        PRIVATE_FORMAT: GARBAGE_HANDLE,
        GDI_OBJECT_FORMAT: GARBAGE_HANDLE,
    }
    api.contents.update(garbage)

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        snapshot = _clipboard(api).snapshot()

    assert _entries(snapshot) == [(CF_DIB, None, DIB_BYTES)]
    assert api.requested_formats == [CF_DIB]
    assert "CF_BITMAP" in caplog.text
    assert "GDI object handle" in caplog.text


def test_ansi_and_oem_text_are_not_copied_when_unicode_text_is_present() -> None:
    api = FakeClipboardApi()
    _hold(
        api,
        (CF_TEXT, b"abc\x00"),
        (CF_OEMTEXT, b"abc\x00"),
        (CF_UNICODETEXT, TEXT_BYTES),
        (CF_LOCALE, b"\x09\x04\x00\x00"),
    )

    snapshot = _clipboard(api).snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_UNICODETEXT, CF_LOCALE]
    assert api.requested_formats == [CF_UNICODETEXT, CF_LOCALE]


def test_both_bitmap_formats_are_copied_because_the_original_is_unknown() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIBV5, DIB_BYTES + b"v5"), (CF_DIB, DIB_BYTES))
    api.contents[CF_BITMAP] = GARBAGE_HANDLE

    snapshot = _clipboard(api).snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_DIBV5, CF_DIB]


def test_a_registered_format_is_restored_by_name_when_its_id_differs() -> None:
    source = FakeClipboardApi()
    png = source.register_clipboard_format("PNG")
    _hold(source, (png, b"\x89PNG"), (CF_DIB, DIB_BYTES))
    snapshot = _clipboard(source).snapshot()

    target = FakeClipboardApi()
    target.register_clipboard_format("a format registered first")
    target.register_clipboard_format("another one")
    _clipboard(target).restore(snapshot)

    assert target.formats["PNG"] != png
    assert target.data_of(target.formats["PNG"]) == b"\x89PNG"
    assert png not in target.contents
    assert target.data_of(CF_DIB) == DIB_BYTES


def test_a_registered_format_that_cannot_be_registered_is_left_out(
    caplog: pytest.LogCaptureFixture,
) -> None:
    source = FakeClipboardApi()
    png = source.register_clipboard_format("PNG")
    _hold(source, (png, b"\x89PNG"), (CF_DIB, DIB_BYTES))
    snapshot = _clipboard(source).snapshot()

    target = FakeClipboardApi(fail_register_names={"PNG"})
    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        _clipboard(target).restore(snapshot)

    assert target.data_of(CF_DIB) == DIB_BYTES
    assert "PNG" in caplog.text
    assert target.leaked_handles() == set()


def test_a_registered_format_without_a_name_is_left_out(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi()
    _hold(api, (0xC999, b"nameless"), (CF_DIB, DIB_BYTES))

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        snapshot = _clipboard(api).snapshot()

    assert _entries(snapshot) == [(CF_DIB, None, DIB_BYTES)]
    assert "0xC999" in caplog.text


def test_a_format_without_data_is_left_out() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_HDROP, b""), (CF_DIB, DIB_BYTES))

    assert _entries(_clipboard(api).snapshot()) == [(CF_DIB, None, DIB_BYTES)]


def test_an_unreadable_format_is_left_out_without_failing_the_snapshot(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_HDROP, FILE_LIST_BYTES), (CF_DIB, DIB_BYTES))
    api.unreadable_formats = {CF_HDROP}

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        snapshot = _clipboard(api).snapshot()

    assert _entries(snapshot) == [(CF_DIB, None, DIB_BYTES)]
    assert "CF_HDROP" in caplog.text


def test_unlockable_memory_leaves_the_format_out(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    api.fail_lock = True

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        assert _clipboard(api).snapshot().is_empty

    assert "CF_DIB" in caplog.text
    assert not api.is_open


def test_a_snapshot_over_the_limit_keeps_only_the_text_formats_and_logs_what_was_dropped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardApi()
    png = api.register_clipboard_format("PNG")
    _hold(
        api,
        (CF_UNICODETEXT, TEXT_BYTES),
        (CF_DIB, bytes(120)),
        (png, bytes(10)),
        (CF_LOCALE, b"\x09\x04\x00\x00"),
    )

    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        snapshot = _clipboard(api, limit=100).snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_UNICODETEXT, CF_LOCALE]
    assert png not in api.requested_formats
    records = [record for record in caplog.records if record.levelno == logging.INFO]
    assert len(records) == 1
    assert "CF_DIB" in records[0].message
    assert "PNG" in records[0].message
    assert "100" in records[0].message
    assert api.leaked_handles() == set()


def test_a_format_over_the_limit_is_never_copied_out_of_memory() -> None:
    api = CopyRecordingApi()
    _hold(api, (CF_DIB, bytes(500)), (CF_UNICODETEXT, TEXT_BYTES))

    snapshot = _clipboard(api, limit=100).snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_UNICODETEXT]
    assert api.copied_sizes == [len(TEXT_BYTES)]


def test_a_snapshot_that_exactly_fills_the_limit_is_kept_whole() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, bytes(60)), (CF_HDROP, bytes(40)))

    snapshot = _clipboard(api, limit=100).snapshot()

    assert [entry.format_id for entry in snapshot.entries] == [CF_DIB, CF_HDROP]


def test_text_is_kept_even_when_the_text_alone_exceeds_the_limit() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_UNICODETEXT, bytes(200)))

    assert [entry.format_id for entry in _clipboard(api, limit=100).snapshot().entries] == [
        CF_UNICODETEXT
    ]


def test_a_clipboard_of_only_oversized_formats_snapshots_as_empty() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, bytes(500)))

    assert _clipboard(api, limit=100).snapshot().is_empty


def test_a_restore_that_writes_no_format_is_an_error_and_frees_everything() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()
    api.fail_set_formats = {CF_DIB}

    with pytest.raises(ClipboardUnavailableError, match="rejected every saved format"):
        clipboard.restore(snapshot)

    assert api.leaked_handles() == set()
    assert not api.is_open


def test_a_rejected_format_does_not_stop_the_others(caplog: pytest.LogCaptureFixture) -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_HDROP, FILE_LIST_BYTES), (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()
    api.fail_set_formats = {CF_HDROP}

    with caplog.at_level(logging.WARNING, logger=LOGGER_NAME):
        clipboard.restore(snapshot)

    assert api.data_of(CF_DIB) == DIB_BYTES
    assert CF_HDROP not in api.contents
    assert "CF_HDROP" in caplog.text
    assert api.leaked_handles() == set()


def test_a_restore_reports_a_clipboard_that_cannot_be_emptied() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()
    api.fail_empty = True

    with pytest.raises(ClipboardUnavailableError, match="cannot be emptied"):
        clipboard.restore(snapshot)

    assert not api.is_open


def test_a_clipboard_held_by_another_application_is_retried_for_both_calls() -> None:
    api = FakeClipboardApi(busy_attempts=2)
    _hold(api, (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)

    snapshot = clipboard.snapshot()
    api.busy_attempts = api.open_calls + 2
    clipboard.restore(snapshot)

    assert api.data_of(CF_DIB) == DIB_BYTES


def test_a_clipboard_held_past_the_retries_fails_the_snapshot_with_its_owner() -> None:
    api = FakeClipboardApi(busy_attempts=3, busy_window=0x2048, busy_pid=4321)

    with pytest.raises(ClipboardHeldError) as raised:
        _clipboard(api).snapshot()

    assert raised.value.owner_pid == 4321
    assert raised.value.owner_window == 0x2048


def test_a_clipboard_held_past_the_retries_fails_the_restore_with_its_owner() -> None:
    api = FakeClipboardApi(busy_attempts=3, busy_window=0x2048, busy_pid=4321)
    snapshot = ClipboardSnapshot((ClipboardEntry(CF_DIB, None, DIB_BYTES),))

    with pytest.raises(ClipboardHeldError) as raised:
        _clipboard(api).restore(snapshot)

    assert raised.value.owner_pid == 4321
    assert raised.value.owner_window == 0x2048


PREDEFINED_FORMATS = [4, 5, 6, CF_DIB, 10, 11, 12, CF_UNICODETEXT, CF_HDROP, CF_LOCALE, CF_DIBV5]
REGISTERED_NAMES = st.text(
    alphabet=string.ascii_lowercase + string.digits + " _-", min_size=1
).filter(lambda name: unrestorable_name_reason(name) is None)


@given(
    formats=st.dictionaries(
        st.one_of(st.sampled_from(PREDEFINED_FORMATS), REGISTERED_NAMES),
        st.binary(min_size=1, max_size=64),
        max_size=8,
    )
)
def test_restoring_a_snapshot_reproduces_every_global_memory_format(
    formats: dict[int | str, bytes],
) -> None:
    source = FakeClipboardApi()
    ids = {
        key: key if isinstance(key, int) else source.register_clipboard_format(key)
        for key in formats
    }
    _hold(source, *((ids[key], data) for key, data in formats.items()))
    snapshot = _clipboard(source).snapshot()

    target = FakeClipboardApi()
    target.register_clipboard_format("shifts the registered identifiers")
    _clipboard(target).restore(snapshot)

    restored = {
        key: target.data_of(key if isinstance(key, int) else target.formats[key]) for key in formats
    }
    assert restored == formats
    expected_order = [key if isinstance(key, int) else target.formats[key] for key in formats]
    assert list(target.contents)[: len(formats)] == expected_order
    assert target.leaked_handles() == set()


def test_an_unreadable_text_format_is_requested_once_when_the_limit_is_exceeded() -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_UNICODETEXT, TEXT_BYTES), (CF_DIB, bytes(500)), (CF_LOCALE, b"\x09\x04\x00\x00"))
    api.unreadable_formats = {CF_UNICODETEXT, CF_LOCALE}

    snapshot = _clipboard(api, limit=100).snapshot()

    assert snapshot.is_empty
    assert api.requested_formats == [CF_UNICODETEXT, CF_DIB, CF_LOCALE]


def test_a_format_that_runs_out_of_memory_on_restore_is_reported_and_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardApi()
    _hold(api, (CF_DIB, DIB_BYTES))
    clipboard = _clipboard(api)
    snapshot = clipboard.snapshot()
    api.fail_alloc = True

    with (
        caplog.at_level(logging.WARNING, logger=LOGGER_NAME),
        pytest.raises(ClipboardUnavailableError, match="rejected every saved format"),
    ):
        clipboard.restore(snapshot)

    assert "CF_DIB" in caplog.text
    assert "out of memory" in caplog.text
    assert not api.is_open


def test_the_ole_bookkeeping_formats_are_neither_requested_nor_copied(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardApi()
    png = api.register_clipboard_format("PNG")
    data_object = api.register_clipboard_format("DataObject")
    private_data = api.register_clipboard_format("Ole Private Data")
    _hold(
        api,
        (data_object, b"\x10\x20\x30\x40"),
        (private_data, bytes(32)),
        (png, b"\x89PNG"),
        (CF_DIB, DIB_BYTES),
    )
    clipboard = _clipboard(api)

    with caplog.at_level(logging.DEBUG, logger=LOGGER_NAME):
        snapshot = clipboard.snapshot()

    assert _entries(snapshot) == [(png, "PNG", b"\x89PNG"), (CF_DIB, None, DIB_BYTES)]
    assert api.requested_formats == [png, CF_DIB]
    assert "DataObject" in caplog.text
    assert "Ole Private Data" in caplog.text
    assert "OLE data object" in caplog.text

    clipboard.restore(snapshot)
    assert data_object not in api.contents
    assert private_data not in api.contents
