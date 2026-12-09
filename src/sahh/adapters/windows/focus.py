"""Foreground window capture and restoration through Win32."""

from typing import Protocol


class FocusApi(Protocol):
    """Win32 foreground-window calls."""

    def get_foreground_window(self) -> int:
        """GetForegroundWindow; return 0 when no window holds foreground focus."""
        ...

    def set_foreground_window(self, window: int) -> bool:
        """SetForegroundWindow; return whether focus moved to ``window``."""
        ...


class WindowsFocusTracker:
    """``FocusTracker`` over ``GetForegroundWindow`` and ``SetForegroundWindow``."""

    def __init__(self, api: FocusApi) -> None:
        """Create a focus tracker backed by ``api``."""
        self._api = api

    def capture_focus(self) -> int | None:
        """Return the current foreground window handle, or ``None`` if none is focused."""
        window = self._api.get_foreground_window()
        return window if window != 0 else None

    def restore_focus(self, window: int) -> bool:
        """Restore focus to ``window``."""
        if window == 0:
            return False
        return self._api.set_foreground_window(window)
