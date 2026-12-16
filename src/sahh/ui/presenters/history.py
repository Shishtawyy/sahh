"""Qt-free presenter and view models for the Recent fixes tray submenu."""

import logging
from dataclasses import dataclass
from typing import Protocol

from sahh.core.history import FixHistory, FixRecord, FixTarget, RecordedFix
from sahh.core.ports import Notifier
from sahh.core.undo import UndoService
from sahh.errors import PlatformError

logger = logging.getLogger(__name__)

NOTIFICATION_TITLE = "Sahh"
RECENT_FIXES_TEXT = "Recent fixes"
EMPTY_HISTORY_TEXT = "No fixes yet"
RESTORE_ORIGINAL_TEXT = "Restore original"
COPY_ORIGINAL_TEXT = "Copy original"
COPY_FIXED_TEXT = "Copy fixed"
RESTORE_SKIPPED_MESSAGE = (
    "Clipboard content has changed since this fix; choose Copy original to replace it."
)
MAX_PREVIEW_LENGTH = 32
ELLIPSIS = "\u2026"
DEFAULT_FIXER_LABEL = "Fix"

FIXER_LABELS: dict[str, str] = {
    "baked_repair": "Baked-text repair",
    "layout_swap": "Wrong-layout fix",
    "preshape": "Pre-shaping",
}
_LINE_BREAK_AND_TAB_TRANSLATION = str.maketrans(
    {
        "\r": " ",
        "\n": " ",
        "\t": " ",
        "\v": " ",
        "\f": " ",
        "\x85": " ",
        "\u2028": " ",
        "\u2029": " ",
    }
)


@dataclass(frozen=True, slots=True)
class HistoryEntryViewModel:
    """Presentation state of one recorded fix in the Recent fixes submenu."""

    index: int
    label: str
    restore_text: str = RESTORE_ORIGINAL_TEXT
    copy_original_text: str = COPY_ORIGINAL_TEXT
    copy_fixed_text: str = COPY_FIXED_TEXT
    actions_enabled: bool = True
    restore_available: bool = True


@dataclass(frozen=True, slots=True)
class HistoryMenuViewModel:
    """Complete presentation state of the Recent fixes submenu."""

    title: str
    entries: tuple[HistoryEntryViewModel, ...]
    empty_text: str = EMPTY_HISTORY_TEXT


class HistoryMenuView(Protocol):
    """Thin submenu view updated by ``HistoryMenuPresenter``."""

    def render_history(self, model: HistoryMenuViewModel) -> None:
        """Render ``model`` into the Recent fixes submenu."""
        ...


def format_fixer_label(fixer_id: str) -> str:
    """Return a human-readable label for ``fixer_id``."""
    known = FIXER_LABELS.get(fixer_id)
    if known is not None:
        return known
    cleaned = fixer_id.replace("_", " ").strip()
    return cleaned.capitalize() if cleaned else DEFAULT_FIXER_LABEL


def format_output_preview(text: str, max_length: int = MAX_PREVIEW_LENGTH) -> str:
    """Flatten ``text`` onto one line and truncate to ``max_length`` with an ellipsis."""
    normalized = text.replace("\r\n", " ").translate(_LINE_BREAK_AND_TAB_TRANSLATION).strip()
    if len(normalized) <= max_length:
        return normalized
    return f"{normalized[: max_length - 1]}{ELLIPSIS}"


def format_history_entry_label(
    entry: RecordedFix, max_preview_length: int = MAX_PREVIEW_LENGTH
) -> str:
    """Format ``entry`` with its fixer name, local ``HH:MM`` time and single-line output preview."""
    fixer = format_fixer_label(entry.fix.fixer_id)
    timestamp = entry.recorded_at.strftime("%H:%M")
    preview = format_output_preview(entry.fix.fixed, max_length=max_preview_length)
    if not preview:
        return f"{fixer} ({timestamp})"
    return f"{fixer} ({timestamp}): {preview}"


class HistoryMenuPresenter:
    """Builds the Recent fixes submenu on demand and runs ``UndoService`` actions."""

    def __init__(
        self,
        view: HistoryMenuView,
        history: FixHistory,
        undo_service: UndoService | None,
        notifier: Notifier | None = None,
    ) -> None:
        """Create a presenter for the Recent fixes submenu."""
        self._view = view
        self._history = history
        self._undo_service = undo_service
        self._notifier = notifier
        self._snapshot: tuple[RecordedFix, ...] = ()

    def refresh(self) -> None:
        """Snapshot current ``FixHistory`` entries and render the submenu."""
        self._snapshot = self._history.recorded_entries()
        actions_enabled = self._undo_service is not None
        entries = tuple(
            HistoryEntryViewModel(
                index=index,
                label=format_history_entry_label(entry),
                actions_enabled=actions_enabled,
                # A fix pasted in place is not on the clipboard to restore (docs/adr/0021).
                restore_available=entry.fix.target is FixTarget.CLIPBOARD,
            )
            for index, entry in enumerate(self._snapshot)
        )
        self._view.render_history(
            HistoryMenuViewModel(
                title=RECENT_FIXES_TEXT,
                entries=entries,
            )
        )

    def restore_original(self, index: int) -> bool:
        """Restore the original text of the entry at ``index`` if its fix is still on clipboard."""
        fix = self._fix_at(index)
        if fix is None or self._undo_service is None or fix.target is not FixTarget.CLIPBOARD:
            return False
        try:
            restored = self._undo_service.restore_original(fix)
        except PlatformError as error:
            self._report_clipboard_error(error)
            return False
        if not restored:
            # Content is never logged (docs/adr/0006).
            logger.info("skipped restoring %s fix because clipboard changed", fix.fixer_id)
            if self._notifier is not None:
                self._notifier.notify(NOTIFICATION_TITLE, RESTORE_SKIPPED_MESSAGE)
        return restored

    def copy_original(self, index: int) -> bool:
        """Copy the original text of the entry at ``index`` to the clipboard."""
        fix = self._fix_at(index)
        if fix is None or self._undo_service is None:
            return False
        try:
            self._undo_service.copy_original(fix)
        except PlatformError as error:
            self._report_clipboard_error(error)
            return False
        logger.info(
            "copied original text of %s fix (%d characters)",
            fix.fixer_id,
            len(fix.original),
        )
        return True

    def copy_fixed(self, index: int) -> bool:
        """Copy the repaired text of the entry at ``index`` to the clipboard."""
        fix = self._fix_at(index)
        if fix is None or self._undo_service is None:
            return False
        try:
            self._undo_service.copy_fixed(fix)
        except PlatformError as error:
            self._report_clipboard_error(error)
            return False
        logger.info("copied fixed text of %s fix (%d characters)", fix.fixer_id, len(fix.fixed))
        return True

    def _fix_at(self, index: int) -> FixRecord | None:
        if 0 <= index < len(self._snapshot):
            return self._snapshot[index].fix
        return None

    def _report_clipboard_error(self, error: PlatformError) -> None:
        logger.warning("history clipboard action failed: %s", error)
        if self._notifier is not None:
            self._notifier.notify(NOTIFICATION_TITLE, str(error))
