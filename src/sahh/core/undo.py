"""Reversal of recorded fixes."""

import logging

from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.ports import ClipboardBackend

logger = logging.getLogger(__name__)


class UndoService:
    """Puts original text back, but only where the fixed text is still in place.

    A fix is undone only while the clipboard still holds its output, so content the user
    copied afterwards is never overwritten.
    """

    def __init__(self, history: FixHistory, clipboard: ClipboardBackend) -> None:
        """Create a service.

        Args:
            history: Fixes that may be reverted.
            clipboard: Clipboard the fixes were written to.
        """
        self._history = history
        self._clipboard = clipboard

    def undo_last(self) -> bool:
        """Restore the original of the newest fix; return whether anything changed."""
        latest = self._history.latest()
        return latest is not None and self.restore_original(latest)

    def restore_original(self, fix: FixRecord) -> bool:
        """Restore the original of ``fix``; return whether anything changed.

        Only a fix applied to the clipboard can be restored there. A fix pasted in place left
        the previous clipboard content behind, so the clipboard holding the same text says
        nothing about that fix.
        """
        if fix.target is not FixTarget.CLIPBOARD:
            return False
        if self._clipboard.read_text() != fix.fixed:
            return False
        self._clipboard.write_text(fix.original)
        # Lengths only: the history's content is never logged (docs/adr/0006).
        logger.info("restored a %s fix of %d characters", fix.fixer_id, len(fix.original))
        return True

    def copy_original(self, fix: FixRecord) -> None:
        """Put the text from before ``fix`` on the clipboard."""
        self._clipboard.write_text(fix.original)

    def copy_fixed(self, fix: FixRecord) -> None:
        """Put the text produced by ``fix`` on the clipboard."""
        self._clipboard.write_text(fix.fixed)

    def revert(self, text: str, fixer_id: str) -> str | None:
        """Return the original of the newest fix by ``fixer_id`` that produced ``text``, if any.

        Pressing a fixer's hotkey again on its own output uses this to undo the fix in place;
        another fixer's hotkey applies its own fix instead.
        """
        fix = self._history.find_by_output(text, fixer_id)
        return None if fix is None else fix.original
