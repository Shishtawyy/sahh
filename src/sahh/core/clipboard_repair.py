"""Qt-free clipboard repair: watches copies, then offers, applies or undoes a fix."""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from sahh.core.clipboard_snapshot import ClipboardSnapshot
from sahh.core.detection import Detection
from sahh.core.fixer import Fixer
from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.policy import ClipboardMode, PolicyDecision
from sahh.core.ports import (
    ClipboardBackend,
    ClipboardWatcher,
    Notifier,
    RepairNotice,
    RepairPrompt,
    SettingsStore,
)
from sahh.core.undo import UndoService
from sahh.errors import PlatformError

logger = logging.getLogger(__name__)

NOTIFICATION_TITLE = "Sahh"
NO_TEXT_MESSAGE = "The clipboard holds no text to fix."
NOTHING_TO_FIX_MESSAGE = "The clipboard text needs no repair."
CLIPBOARD_CHANGED_MESSAGE = "The clipboard changed before the fix; nothing was changed."
UNDO_SKIPPED_MESSAGE = (
    "The clipboard changed since the fix; use Recent fixes to copy the original text."
)


@dataclass(frozen=True, slots=True)
class ClipboardRepairDependencies:
    """Ports and collaborators of ``ClipboardRepairService``.

    Attributes:
        clipboard: The system clipboard.
        watcher: Reports each clipboard change.
        fixer: The fixer offered for copied text, the baked-text repair in the desktop shell.
        history: Where applied fixes are recorded.
        undo_service: Restores the original of a recorded fix while its output is in place.
        settings_store: Source of the mode and thresholds, read at every change.
        prompt: Offers a fix in Ask first mode and Undo after every fix.
        notifier: Tray messages for outcomes that need no decision.
    """

    clipboard: ClipboardBackend
    watcher: ClipboardWatcher
    fixer: Fixer
    history: FixHistory
    undo_service: UndoService
    settings_store: SettingsStore
    prompt: RepairPrompt
    notifier: Notifier


@dataclass(frozen=True, slots=True, repr=False)
class _Offer:
    text: str
    detection: Detection


@dataclass(frozen=True, slots=True, repr=False)
class _AppliedFix:
    record: FixRecord
    # Everything the copy put on the clipboard: the fix writes text alone, so undoing it from
    # the text would lose the rich text, cells or images copied with it.
    copied: ClipboardSnapshot


class ClipboardRepairService:
    """Repairs copied text according to the clipboard mode (design 2.2, docs/adr/0021).

    In Ask first mode the clipboard is unchanged until the user accepts; in Auto-fix mode it is
    repaired at once. Each fix is recorded and offered for undo. Sahh's own writes are never
    inspected, so a fix or an undo cannot start another one.
    """

    def __init__(self, dependencies: ClipboardRepairDependencies) -> None:
        """Create a service; it watches nothing until ``start``."""
        self._deps = dependencies
        self._offer: _Offer | None = None
        self._handled_sequence: int | None = None
        # Only the newest fix keeps its snapshot, which can run to the snapshot size limit.
        self._last_fix: _AppliedFix | None = None
        self._suspensions = 0

    def start(self) -> None:
        """Start reacting to clipboard changes.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be watched.
        """
        self._deps.watcher.start(self.handle_clipboard_change)

    def stop(self) -> None:
        """Stop watching and close any prompt."""
        self._deps.watcher.stop()
        self._withdraw()

    @contextmanager
    def suspended(self) -> Iterator[None]:
        """Leave the clipboard alone while the block runs; its changes are never inspected.

        A wrong-layout conversion copies the selection and later puts the previous content
        back. Its target picker runs a nested event loop, in which queued change notifications,
        the hotkey and the prompt's buttons would otherwise act on the copied selection.
        """
        self._suspensions += 1
        try:
            yield
        finally:
            self._suspensions -= 1
            if not self._suspensions:
                self._handled_sequence = self._deps.clipboard.sequence_number()

    def handle_clipboard_change(self) -> None:
        """Inspect new clipboard content and offer or apply a fix as the mode calls for."""
        if self._suspensions:
            return
        sequence = self._deps.clipboard.sequence_number()
        # Several queued notifications can describe one change.
        if sequence == self._handled_sequence:
            return
        self._handled_sequence = sequence
        if self._deps.clipboard.holds_own_text():
            # A fix or an undo Sahh just wrote: its Undo prompt stays.
            return
        self._withdraw()
        policy = self._deps.settings_store.load().confidence_policy()
        if policy.mode is ClipboardMode.OFF:
            return
        text = self._read_text(report=False)
        if not text:
            return
        detection = self._deps.fixer.detect(text)
        decision = policy.decide(detection)
        logger.debug(
            "copied text of %d characters: %s at confidence %.2f",
            len(text),
            decision.value,
            detection.confidence,
        )
        if decision is PolicyDecision.ASK:
            self._ask(_Offer(text, detection))
        elif decision is PolicyDecision.APPLY:
            self._apply(text, detection)

    def fix_clipboard(self) -> bool:
        """Repair the clipboard text now, whatever the mode; return whether it changed.

        Pressed again on Sahh's own output of a clipboard fix, it restores the original. Text
        below the Ask first threshold is left unchanged, as the fixer's evidence is too weak.
        """
        if self._suspensions:
            logger.info("skipped a manual clipboard fix during a wrong-layout conversion")
            return False
        return self._fix_now()

    def _fix_now(self) -> bool:
        self._withdraw()
        text = self._read_text(report=True)
        if text is None:
            return False
        if not text:
            self._notify(NO_TEXT_MESSAGE)
            return False
        if self._revert(text):
            return True
        detection = self._deps.fixer.detect(text)
        threshold = self._deps.settings_store.load().clipboard_ask_threshold
        if not detection.meets(threshold):
            logger.info(
                "manual fix found nothing to repair in %d characters at confidence %.2f",
                len(text),
                detection.confidence,
            )
            self._notify(NOTHING_TO_FIX_MESSAGE)
            return False
        if not self._apply(text, detection):
            self._notify(NOTHING_TO_FIX_MESSAGE)
            return False
        return True

    def _ask(self, offer: _Offer) -> None:
        self._offer = offer
        logger.info(
            "offered a %s fix of %d characters at confidence %.2f",
            self._deps.fixer.fixer_id,
            len(offer.text),
            offer.detection.confidence,
        )
        self._deps.prompt.offer_fix(
            self._notice(offer.text, offer.detection), lambda: self._accept(offer)
        )

    def _accept(self, offer: _Offer) -> None:
        if offer is not self._offer or self._suspensions:
            return
        self._offer = None
        text = self._read_text(report=True)
        if text != offer.text:
            # The change notification is still queued; the user saw the offer for other text.
            logger.info("skipped an accepted fix because the clipboard changed")
            if text is not None:
                self._notify(CLIPBOARD_CHANGED_MESSAGE)
            return
        self._apply(offer.text, offer.detection)

    def _apply(self, text: str, detection: Detection) -> bool:
        fixed = self._deps.fixer.fix(text)
        if fixed == text:
            logger.info(
                "the %s fix left %d characters unchanged", self._deps.fixer.fixer_id, len(text)
            )
            return False
        try:
            copied = self._deps.clipboard.snapshot()
            self._deps.clipboard.write_text(fixed)
        except PlatformError as error:
            logger.warning("cannot replace the clipboard text: %s", error)
            self._notify(str(error))
            return False
        fix = FixRecord(
            fixer_id=self._deps.fixer.fixer_id,
            original=text,
            fixed=fixed,
            confidence=detection.confidence,
            target=FixTarget.CLIPBOARD,
        )
        self._deps.history.record(fix)
        applied = _AppliedFix(fix, copied)
        self._last_fix = applied
        logger.info(
            "applied a %s fix to %d characters at confidence %.2f",
            fix.fixer_id,
            len(text),
            detection.confidence,
        )
        self._deps.prompt.offer_undo(self._notice(text, detection), lambda: self._undo(applied))
        return True

    def _undo(self, applied: _AppliedFix) -> None:
        if self._suspensions:
            logger.info("skipped undoing a clipboard fix during a wrong-layout conversion")
            return
        try:
            restored = self._restore_copied(applied)
        except PlatformError as error:
            logger.warning("cannot undo the clipboard fix: %s", error)
            self._notify(str(error))
            return
        if not restored:
            logger.info(
                "skipped undoing a %s fix because the clipboard changed", applied.record.fixer_id
            )
            self._notify(UNDO_SKIPPED_MESSAGE)

    def _restore_copied(self, applied: _AppliedFix) -> bool:
        clipboard = self._deps.clipboard
        # The fixed text copied again from elsewhere comes with formats of its own, which the
        # snapshot must not replace.
        if not clipboard.holds_own_text() or clipboard.read_text() != applied.record.fixed:
            return False
        clipboard.restore(applied.copied)
        if self._last_fix is applied:
            self._last_fix = None
        logger.info(
            "restored the clipboard from before a %s fix of %d characters",
            applied.record.fixer_id,
            len(applied.record.original),
        )
        return True

    def _revert(self, text: str) -> bool:
        # Only Sahh's own write proves the text is that fix's output; the same text copied
        # from another application is new content to inspect.
        if not self._deps.clipboard.holds_own_text():
            return False
        fix = self._deps.history.find_by_output(text, self._deps.fixer.fixer_id)
        if fix is None:
            return False
        try:
            if self._last_fix is not None and self._last_fix.record is fix:
                return self._restore_copied(self._last_fix)
            return self._deps.undo_service.restore_original(fix)
        except PlatformError as error:
            logger.warning("cannot restore the original clipboard text: %s", error)
            self._notify(str(error))
            return True

    def _read_text(self, *, report: bool) -> str | None:
        """Return the clipboard text, ``""`` when it holds none, ``None`` when unreadable."""
        try:
            text = self._deps.clipboard.read_text()
        except PlatformError as error:
            logger.warning("cannot read the clipboard: %s", error)
            if report:
                self._notify(str(error))
            return None
        return text or ""

    def _withdraw(self) -> None:
        self._offer = None
        self._deps.prompt.dismiss()

    def _notice(self, text: str, detection: Detection) -> RepairNotice:
        return RepairNotice(
            fixer_id=self._deps.fixer.fixer_id,
            confidence=detection.confidence,
            reason=detection.reason,
            length=len(text),
        )

    def _notify(self, message: str) -> None:
        self._deps.notifier.notify(NOTIFICATION_TITLE, message)
