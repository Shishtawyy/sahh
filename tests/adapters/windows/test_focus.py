from dataclasses import dataclass

from sahh.adapters.windows.focus import WindowsFocusTracker
from sahh.core.ports import FocusTracker


@dataclass
class FakeFocusApi:
    foreground: int = 0x1234
    allow_restore: bool = True

    def get_foreground_window(self) -> int:
        return self.foreground

    def set_foreground_window(self, window: int) -> bool:
        if not self.allow_restore:
            return False
        self.foreground = window
        return True


def test_satisfies_focus_tracker_port() -> None:
    assert isinstance(WindowsFocusTracker(FakeFocusApi()), FocusTracker)


def test_captures_and_restores_non_zero_window_handles() -> None:
    api = FakeFocusApi(foreground=0x2222)
    tracker = WindowsFocusTracker(api)
    assert tracker.capture_focus() == 0x2222

    api.foreground = 0x3333
    assert tracker.restore_focus(0x2222)
    assert api.foreground == 0x2222


def test_handles_missing_focus_and_rejected_restore() -> None:
    api = FakeFocusApi(foreground=0, allow_restore=False)
    tracker = WindowsFocusTracker(api)
    assert tracker.capture_focus() is None
    assert not tracker.restore_focus(0)
    assert not tracker.restore_focus(0x2222)
