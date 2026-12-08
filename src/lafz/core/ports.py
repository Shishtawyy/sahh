"""Interfaces the core expects from platform adapters."""

from typing import Protocol, runtime_checkable


@runtime_checkable
class ClipboardBackend(Protocol):
    """Plain-text access to the system clipboard."""

    def read_text(self) -> str | None:
        """Return the clipboard text, or ``None`` if the clipboard holds no text."""
        ...

    def write_text(self, text: str) -> None:
        """Replace the clipboard content with ``text``, tagged as written by Lafz."""
        ...

    def holds_own_text(self) -> bool:
        """Return whether the current clipboard content was written by Lafz.

        Tagged content is never inspected again, so a fix cannot trigger another one.
        """
        ...
