"""Clipboard change notifications through AddClipboardFormatListener."""

import logging
from collections.abc import Callable
from typing import Protocol

from sahh.errors import ClipboardUnavailableError

logger = logging.getLogger(__name__)

# Registered formats by which an application marks its clipboard content as not for clipboard
# monitors. Password managers set them on copied secrets: "Clipboard Viewer Ignore" is the
# convention clipboard managers honour, and Microsoft's "Cloud Clipboard and Clipboard History
# Formats" documentation defines ExcludeClipboardContentFromMonitorProcessing as excluding the
# content whatever its data. Design section 2.2: password managers are never inspected.
PRIVATE_CONTENT_FORMATS = (
    "Clipboard Viewer Ignore",
    "ExcludeClipboardContentFromMonitorProcessing",
)


class ClipboardListenerApi(Protocol):
    """The Win32 calls the clipboard watcher needs, with handles as integers.

    Functions return 0 or ``False`` on failure, as their Win32 counterparts do.
    """

    def create_listener_window(self) -> int:
        """Create a message-only window owned by the calling thread."""
        ...

    def destroy_window(self, window: int) -> bool:
        """DestroyWindow."""
        ...

    def add_clipboard_format_listener(self, window: int) -> bool:
        """AddClipboardFormatListener."""
        ...

    def remove_clipboard_format_listener(self, window: int) -> bool:
        """RemoveClipboardFormatListener."""
        ...

    def register_clipboard_format(self, name: str) -> int:
        """RegisterClipboardFormatW."""
        ...

    def is_clipboard_format_available(self, format_id: int) -> bool:
        """IsClipboardFormatAvailable, which needs no open clipboard."""
        ...


class WindowsClipboardWatcher:
    """Reports clipboard changes posted to a message-only listener window.

    Windows posts ``WM_CLIPBOARDUPDATE`` to the window after every change, so nothing polls.
    The message reaches the thread's queue, where the shell's native event filter hands the
    window it names to ``dispatch``. Posted messages wait while a conversion pumps only sent
    messages (docs/adr/0019), so a change is never handled in the middle of one.
    """

    def __init__(self, api: ClipboardListenerApi) -> None:
        """Create a watcher that is not yet listening.

        Args:
            api: Win32 clipboard listener functions.
        """
        self._api = api
        self._private_formats = self._register_private_formats()
        self._window = 0
        self._on_change: Callable[[], None] | None = None

    def start(self, on_change: Callable[[], None]) -> None:
        """Listen for clipboard changes and call ``on_change`` for each one not marked private.

        Raises:
            ClipboardUnavailableError: If the listener window cannot be created or registered.
        """
        self.stop()
        window = self._api.create_listener_window()
        if not window:
            message = "cannot create the clipboard listener window"
            raise ClipboardUnavailableError(message)
        if not self._api.add_clipboard_format_listener(window):
            self._api.destroy_window(window)
            message = "cannot register the clipboard format listener"
            raise ClipboardUnavailableError(message)
        self._window = window
        self._on_change = on_change
        logger.info("watching the clipboard for changes")

    def stop(self) -> None:
        """Stop listening and destroy the listener window."""
        if not self._window:
            return
        self._api.remove_clipboard_format_listener(self._window)
        self._api.destroy_window(self._window)
        self._window = 0
        self._on_change = None

    def dispatch(self, window: int) -> bool:
        """Handle a ``WM_CLIPBOARDUPDATE`` addressed to ``window``.

        Args:
            window: The ``hwnd`` of the message.

        Returns:
            Whether the message was this watcher's, so the event loop drops it.
        """
        if not self._window or window != self._window or self._on_change is None:
            return False
        if any(self._api.is_clipboard_format_available(fmt) for fmt in self._private_formats):
            logger.debug("not inspecting clipboard content its source marks private")
            return True
        self._on_change()
        return True

    def _register_private_formats(self) -> tuple[int, ...]:
        formats: list[int] = []
        for name in PRIVATE_CONTENT_FORMATS:
            format_id = self._api.register_clipboard_format(name)
            if format_id:
                formats.append(format_id)
            else:
                logger.warning("cannot register the %s clipboard format", name)
        return tuple(formats)
