"""Interfaces the core expects from platform adapters."""

from collections.abc import Callable
from typing import Protocol, runtime_checkable

from sahh.core.hotkey import Hotkey


@runtime_checkable
class ClipboardBackend(Protocol):
    """Plain-text access to the system clipboard."""

    def read_text(self) -> str | None:
        """Return the clipboard text, or ``None`` if the clipboard holds no text.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be read.
        """
        ...

    def write_text(self, text: str) -> None:
        """Replace the clipboard content with ``text``, tagged as written by Sahh.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be written.
        """
        ...

    def holds_own_text(self) -> bool:
        """Return whether the current clipboard content was written by Sahh.

        Tagged content is never inspected again, so a fix cannot trigger another one.
        """
        ...


@runtime_checkable
class HotkeyBackend(Protocol):
    """System-wide hotkeys."""

    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
        """Call ``callback`` whenever ``hotkey`` is pressed, in any application.

        Raises:
            HotkeyRegistrationError: If the hotkey is taken or already registered.
        """
        ...

    def unregister(self, hotkey: Hotkey) -> None:
        """Release ``hotkey``; releasing an unregistered hotkey does nothing."""
        ...


@runtime_checkable
class InputInjector(Protocol):
    """Synthesized keyboard input to the focused window."""

    def copy(self) -> None:
        """Send the copy shortcut, so the focused window copies its selection.

        Raises:
            InputInjectionError: If the input does not reach the window.
        """
        ...

    def paste(self) -> None:
        """Send the paste shortcut, so the focused window pastes the clipboard.

        Raises:
            InputInjectionError: If the input does not reach the window.
        """
        ...
