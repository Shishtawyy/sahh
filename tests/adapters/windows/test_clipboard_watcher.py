import logging

import pytest

from sahh.adapters.windows.clipboard_watcher import PRIVATE_CONTENT_FORMATS, WindowsClipboardWatcher
from sahh.core.ports import ClipboardWatcher
from sahh.errors import ClipboardUnavailableError
from tests.adapters.windows.fakes import FakeClipboardListenerApi


class Changes:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> None:
        self.count += 1


def _started(api: FakeClipboardListenerApi) -> tuple[WindowsClipboardWatcher, Changes, int]:
    watcher = WindowsClipboardWatcher(api)
    changes = Changes()
    watcher.start(changes)
    (window,) = api.listeners
    return watcher, changes, window


def test_the_watcher_implements_the_port() -> None:
    assert isinstance(WindowsClipboardWatcher(FakeClipboardListenerApi()), ClipboardWatcher)


def test_start_listens_on_a_window_of_its_own() -> None:
    api = FakeClipboardListenerApi()
    _, _, window = _started(api)
    assert api.windows == {window}


def test_an_update_for_the_listener_window_is_reported_and_consumed() -> None:
    watcher, changes, window = _started(FakeClipboardListenerApi())
    assert watcher.dispatch(window)
    assert changes.count == 1


def test_an_update_for_another_window_is_left_to_others() -> None:
    watcher, changes, window = _started(FakeClipboardListenerApi())
    assert not watcher.dispatch(window + 1)
    assert changes.count == 0


def test_nothing_is_reported_before_start_or_after_stop() -> None:
    api = FakeClipboardListenerApi()
    watcher = WindowsClipboardWatcher(api)
    assert not watcher.dispatch(0)
    watcher.start(Changes())
    (window,) = api.listeners
    watcher.stop()
    assert not watcher.dispatch(window)


@pytest.mark.parametrize("name", PRIVATE_CONTENT_FORMATS)
def test_content_marked_private_is_consumed_without_a_report(
    name: str, caplog: pytest.LogCaptureFixture
) -> None:
    api = FakeClipboardListenerApi()
    watcher, changes, window = _started(api)
    api.mark(name)
    with caplog.at_level(logging.DEBUG):
        assert watcher.dispatch(window)
    assert changes.count == 0
    assert "private" in caplog.text


def test_private_content_formats_follow_the_conventions() -> None:
    assert set(PRIVATE_CONTENT_FORMATS) == {
        "Clipboard Viewer Ignore",
        "ExcludeClipboardContentFromMonitorProcessing",
    }


def test_a_private_format_that_cannot_be_registered_is_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    api = FakeClipboardListenerApi(fail_register={"Clipboard Viewer Ignore"})
    with caplog.at_level(logging.WARNING):
        watcher, changes, window = _started(api)
    api.mark("ExcludeClipboardContentFromMonitorProcessing")
    assert watcher.dispatch(window)
    assert changes.count == 0
    assert "Clipboard Viewer Ignore" in caplog.text


def test_a_missing_window_raises() -> None:
    watcher = WindowsClipboardWatcher(FakeClipboardListenerApi(fail_window=True))
    with pytest.raises(ClipboardUnavailableError, match="window"):
        watcher.start(Changes())


def test_a_refused_listener_raises_and_destroys_the_window() -> None:
    api = FakeClipboardListenerApi(fail_listener=True)
    watcher = WindowsClipboardWatcher(api)
    with pytest.raises(ClipboardUnavailableError, match="listener"):
        watcher.start(Changes())
    assert api.windows == set()
    assert len(api.destroyed) == 1


def test_stop_removes_the_listener_and_the_window_once() -> None:
    api = FakeClipboardListenerApi()
    watcher, _, window = _started(api)

    watcher.stop()
    watcher.stop()

    assert api.listeners == set()
    assert api.destroyed == [window]


def test_starting_again_replaces_the_previous_listener() -> None:
    api = FakeClipboardListenerApi()
    watcher, first_changes, first_window = _started(api)
    second_changes = Changes()

    watcher.start(second_changes)

    (second_window,) = api.listeners
    assert first_window in api.destroyed
    assert watcher.dispatch(second_window)
    assert (first_changes.count, second_changes.count) == (0, 1)
