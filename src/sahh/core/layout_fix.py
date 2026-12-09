"""Desktop flow for converting mistyped selected text between installed keyboard layouts."""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from sahh.core.history import FixHistory, FixRecord
from sahh.core.layout import KeyboardLayout
from sahh.core.ports import (
    ClipboardBackend,
    FocusTracker,
    InputInjector,
    LayoutProvider,
    Notifier,
    TargetLayoutPicker,
)
from sahh.core.undo import UndoService
from sahh.errors import PlatformError

logger = logging.getLogger(__name__)

LAYOUT_SWAP_FIXER_ID = "layout_swap"
MIN_USABLE_LAYOUTS = 2
NOTIFICATION_TITLE = "Sahh"
DEFAULT_COPY_POLL_ATTEMPTS = 10
DEFAULT_COPY_POLL_SECONDS = 0.015
DEFAULT_PASTE_SETTLE_SECONDS = 0.05
DEFAULT_FOCUS_SETTLE_SECONDS = 0.03

LayoutTextConverter = Callable[[KeyboardLayout, KeyboardLayout, str], str]


@dataclass(frozen=True, slots=True)
class LayoutFixTiming:
    """Wait intervals around asynchronous clipboard copy, focus restoration and paste."""

    copy_poll_attempts: int = DEFAULT_COPY_POLL_ATTEMPTS
    copy_poll_seconds: float = DEFAULT_COPY_POLL_SECONDS
    paste_settle_seconds: float = DEFAULT_PASTE_SETTLE_SECONDS
    focus_settle_seconds: float = DEFAULT_FOCUS_SETTLE_SECONDS


@dataclass(frozen=True, slots=True)
class LayoutFixDependencies:
    """Ports and services wired into ``LayoutFixService``."""

    pack_layouts: Sequence[KeyboardLayout]
    layout_provider: LayoutProvider
    clipboard: ClipboardBackend
    input_injector: InputInjector
    focus_tracker: FocusTracker
    target_picker: TargetLayoutPicker
    notifier: Notifier
    history: FixHistory
    undo_service: UndoService
    converter: LayoutTextConverter
    timing: LayoutFixTiming = LayoutFixTiming()
    sleep: Callable[[float], None] = time.sleep


def resolve_usable_layouts(
    installed_ids: Sequence[str], pack_layouts: Sequence[KeyboardLayout]
) -> tuple[KeyboardLayout, ...]:
    """Filter ``installed_ids`` to unique pack-backed layouts, logging unbacked ones."""
    by_klid = {
        layout.windows_klid: layout for layout in pack_layouts if layout.windows_klid is not None
    }
    usable: list[KeyboardLayout] = []
    seen_ids: set[str] = set()
    for system_id in installed_ids:
        key = system_id.lower()
        layout = by_klid.get(key)
        if layout is None:
            logger.info("installed keyboard layout %r has no layout pack; ignoring", system_id)
            continue
        if layout.layout_id not in seen_ids:
            seen_ids.add(layout.layout_id)
            usable.append(layout)
    return tuple(usable)


def detect_source_layout(
    text: str, usable: Sequence[KeyboardLayout], active_system_id: str | None
) -> KeyboardLayout | None:
    """Detect which layout in ``usable`` typed ``text``, breaking ties with ``active_system_id``."""
    visible = [char for char in text if not char.isspace()]
    if not visible:
        return None
    counts = {layout.layout_id: _count_layout_characters(visible, layout) for layout in usable}
    best = max(counts.values())
    if best == 0:
        return None
    tied = [layout for layout in usable if counts[layout.layout_id] == best]
    if len(tied) == 1:
        return tied[0]
    normalized_active = active_system_id.lower() if active_system_id is not None else None
    if normalized_active is not None:
        for layout in tied:
            if layout.windows_klid == normalized_active:
                return layout
    if len(tied) < len(usable):
        return tied[0]
    return None


class LayoutFixService:
    """Orchestrates copy, undo/detection, target selection, conversion and paste."""

    def __init__(self, dependencies: LayoutFixDependencies) -> None:
        """Create a wrong-layout fix service."""
        self._deps = dependencies
        self._last_target_id: str | None = None

    def trigger(self) -> bool:
        """Convert or revert the active selection; return whether text was replaced."""
        usable = resolve_usable_layouts(
            self._deps.layout_provider.installed_layout_ids(),
            self._deps.pack_layouts,
        )
        if len(usable) < MIN_USABLE_LAYOUTS:
            logger.warning(
                "wrong-layout fix needs at least %d usable layouts; found %d",
                MIN_USABLE_LAYOUTS,
                len(usable),
            )
            self._deps.notifier.notify(
                NOTIFICATION_TITLE,
                "Wrong-layout fix requires at least two supported keyboard layouts installed.",
            )
            return False

        try:
            return self._convert_selection(usable)
        except PlatformError as error:
            logger.warning("wrong-layout fix could not access clipboard or input: %s", error)
            self._deps.notifier.notify(NOTIFICATION_TITLE, str(error))
            return False

    def _convert_selection(self, usable: Sequence[KeyboardLayout]) -> bool:
        origin_window = self._deps.focus_tracker.capture_focus()
        active_id = self._deps.layout_provider.active_layout_id()
        previous_clipboard = self._deps.clipboard.read_text()

        selected = self._copy_selection()
        if not selected:
            self._restore_clipboard(previous_clipboard)
            logger.info("no text selected for wrong-layout conversion")
            return False

        reverted = self._deps.undo_service.revert(selected, LAYOUT_SWAP_FIXER_ID)
        if reverted is not None:
            self._paste_and_restore(reverted, previous_clipboard)
            logger.info("reverted %s fix of %d characters", LAYOUT_SWAP_FIXER_ID, len(reverted))
            return True

        source = detect_source_layout(selected, usable, active_id)
        if source is None:
            self._restore_clipboard(previous_clipboard)
            logger.info("selection has no unambiguous source layout; leaving unchanged")
            return False

        target = self._select_target(usable, source, origin_window)
        if target is None:
            self._restore_clipboard(previous_clipboard)
            logger.info("target layout selection cancelled")
            return False

        converted = self._deps.converter(source, target, selected)
        if converted == selected:
            self._restore_clipboard(previous_clipboard)
            logger.info("layout conversion produced no change; leaving unchanged")
            return False

        confidence = _conversion_confidence(selected, source)
        self._deps.history.record(
            FixRecord(
                fixer_id=LAYOUT_SWAP_FIXER_ID,
                original=selected,
                fixed=converted,
                confidence=confidence,
            )
        )
        self._paste_and_restore(converted, previous_clipboard)
        logger.info(
            "converted %d characters from %s to %s",
            len(selected),
            source.layout_id,
            target.layout_id,
        )
        return True

    def _copy_selection(self) -> str | None:
        self._deps.clipboard.clear()
        self._deps.input_injector.copy()
        attempts = max(1, self._deps.timing.copy_poll_attempts)
        for attempt in range(1, attempts + 1):
            copied = self._deps.clipboard.read_text()
            if copied:
                return copied
            if attempt < attempts:
                self._deps.sleep(self._deps.timing.copy_poll_seconds)
        return None

    def _select_target(
        self,
        usable: Sequence[KeyboardLayout],
        source: KeyboardLayout,
        origin_window: int | None,
    ) -> KeyboardLayout | None:
        others = [layout for layout in usable if layout.layout_id != source.layout_id]
        if len(others) == 1:
            return others[0]
        ordered = self._order_candidates(others)
        chosen = self._deps.target_picker.choose_target(ordered)
        if origin_window is not None:
            self._deps.focus_tracker.restore_focus(origin_window)
            if chosen is not None:
                self._deps.sleep(self._deps.timing.focus_settle_seconds)
        if chosen is not None:
            self._last_target_id = chosen.layout_id
        return chosen

    def _order_candidates(self, others: Sequence[KeyboardLayout]) -> list[KeyboardLayout]:
        if self._last_target_id is None:
            return list(others)
        preferred = [layout for layout in others if layout.layout_id == self._last_target_id]
        remaining = [layout for layout in others if layout.layout_id != self._last_target_id]
        return [*preferred, *remaining]

    def _paste_and_restore(self, replacement: str, previous_clipboard: str | None) -> None:
        self._deps.clipboard.write_text(replacement)
        self._deps.input_injector.paste()
        self._deps.sleep(self._deps.timing.paste_settle_seconds)
        self._restore_clipboard(previous_clipboard)

    def _restore_clipboard(self, previous_clipboard: str | None) -> None:
        if previous_clipboard is not None:
            self._deps.clipboard.write_text(previous_clipboard)
        else:
            self._deps.clipboard.clear()


def _layout_characters(layout: KeyboardLayout) -> frozenset[str]:
    return frozenset(char for _, output in layout.items() for char in output)


def _count_layout_characters(visible: Sequence[str], layout: KeyboardLayout) -> int:
    characters = _layout_characters(layout)
    return sum(char in characters for char in visible)


def _conversion_confidence(text: str, source: KeyboardLayout) -> float:
    visible = [char for char in text if not char.isspace()]
    if not visible:
        return 0.0
    return _count_layout_characters(visible, source) / len(visible)
