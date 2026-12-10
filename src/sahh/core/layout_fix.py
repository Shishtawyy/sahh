"""Desktop flow for converting mistyped selected text between installed keyboard layouts."""

import logging
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TypeVar

from sahh.core.caret import CaretDirection, caret_steps
from sahh.core.history import FixHistory, FixRecord
from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.ports import (
    ClipboardBackend,
    FocusTracker,
    InputInjector,
    KeyStateReader,
    LayoutProvider,
    LayoutSwitcher,
    Notifier,
    SettingsStore,
    TargetLayoutPicker,
)
from sahh.core.undo import UndoService
from sahh.errors import ClipboardHeldError, PlatformError

logger = logging.getLogger(__name__)

LAYOUT_SWAP_FIXER_ID = "layout_swap"
MIN_USABLE_LAYOUTS = 2
NOTIFICATION_TITLE = "Sahh"
DEFAULT_COPY_TIMEOUT_SECONDS = 1.0
DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS = 1.0
DEFAULT_CLIPBOARD_POLL_SECONDS = 0.01
DEFAULT_PASTE_SETTLE_SECONDS = 0.15
DEFAULT_FOCUS_SETTLE_SECONDS = 0.03
# The hotkey fires on key-down; a copy shortcut sent while the user still holds the hotkey's keys
# can merge with them in the target window and be lost. Half a second covers a normal release.
KEY_RELEASE_TIMEOUT_SECONDS = 0.5
KEY_RELEASE_POLL_SECONDS = 0.01
# Pasting collapses the selection in most editors, so the pasted text is selected again with
# Shift and an arrow key and checked with a copy (ADR 0018). The check waits less than the
# first copy: an empty selection never changes the clipboard and only costs this wait.
DEFAULT_RESELECT_COPY_TIMEOUT_SECONDS = 0.5
# Beyond this many caret stops the key presses take noticeably long, and a text that long is
# rarely converted twice in a row.
MAX_RESELECT_STEPS = 1000
_OPPOSITE = {CaretDirection.LEFT: CaretDirection.RIGHT, CaretDirection.RIGHT: CaretDirection.LEFT}

LayoutTextConverter = Callable[[KeyboardLayout, KeyboardLayout, str], str]
_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class LayoutFixTiming:
    """Bounded timeouts and intervals around clipboard copy, focus restoration and paste."""

    copy_timeout_seconds: float = DEFAULT_COPY_TIMEOUT_SECONDS
    clipboard_access_timeout_seconds: float = DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS
    clipboard_poll_seconds: float = DEFAULT_CLIPBOARD_POLL_SECONDS
    paste_settle_seconds: float = DEFAULT_PASTE_SETTLE_SECONDS
    focus_settle_seconds: float = DEFAULT_FOCUS_SETTLE_SECONDS
    key_release_timeout_seconds: float = KEY_RELEASE_TIMEOUT_SECONDS
    key_release_poll_seconds: float = KEY_RELEASE_POLL_SECONDS
    reselect_copy_timeout_seconds: float = DEFAULT_RESELECT_COPY_TIMEOUT_SECONDS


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
    key_state: KeyStateReader
    layout_switcher: LayoutSwitcher
    settings_store: SettingsStore
    timing: LayoutFixTiming = LayoutFixTiming()
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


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
    return None


class LayoutFixService:
    """Orchestrates copy, undo/detection, target selection, conversion and paste."""

    def __init__(self, dependencies: LayoutFixDependencies) -> None:
        """Create a wrong-layout fix service."""
        self._deps = dependencies
        self._last_target_id: str | None = None

    def trigger(self, hotkey: Hotkey | None = None) -> bool:
        """Convert or revert the active selection; return whether text was replaced.

        Args:
            hotkey: The hotkey that started the action, whose keys are released before the
                copy shortcut is sent; ``None`` when no key is held.
        """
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

        if hotkey is not None:
            self._wait_for_key_release(hotkey)
        try:
            return self._convert_selection(usable)
        except ClipboardHeldError as error:
            window_hex = (
                f"0x{error.owner_window:x}" if error.owner_window is not None else "unknown"
            )
            logger.warning(
                "clipboard stayed held past timeout (owner_pid=%s, owner_window=%s): %s",
                error.owner_pid if error.owner_pid is not None else "unknown",
                window_hex,
                error,
            )
            self._deps.notifier.notify(NOTIFICATION_TITLE, str(error))
            return False
        except PlatformError as error:
            logger.warning("wrong-layout fix could not access clipboard or input: %s", error)
            self._deps.notifier.notify(NOTIFICATION_TITLE, str(error))
            return False

    def _wait_for_key_release(self, hotkey: Hotkey) -> None:
        deadline = self._deps.clock() + max(0.0, self._deps.timing.key_release_timeout_seconds)
        poll_interval = self._deps.timing.key_release_poll_seconds
        held = self._deps.key_state.held_keys(hotkey)
        while held and self._deps.clock() < deadline and poll_interval > 0:
            self._deps.sleep(min(poll_interval, deadline - self._deps.clock()))
            held = self._deps.key_state.held_keys(hotkey)
        if held:
            logger.debug("copy sent while keys were still down: %s", ", ".join(held))

    def _convert_selection(self, usable: Sequence[KeyboardLayout]) -> bool:
        origin_window = self._deps.focus_tracker.capture_focus()
        active_id = self._deps.layout_provider.active_layout_id()
        access_timeout = self._deps.timing.clipboard_access_timeout_seconds
        previous_clipboard = self._with_clipboard_retry(
            self._deps.clipboard.read_text,
            access_timeout,
        )

        selected, clipboard_modified = self._copy_selection()
        if not selected:
            if clipboard_modified:
                self._restore_clipboard(previous_clipboard)
            logger.info("no text selected for wrong-layout conversion")
            return False

        reverted = self._deps.undo_service.revert(selected, LAYOUT_SWAP_FIXER_ID)
        if reverted is not None:
            self._paste_and_restore(reverted, previous_clipboard)
            logger.info("reverted %s fix of %d characters", LAYOUT_SWAP_FIXER_ID, len(reverted))
            # The restored text was typed in the layout that reads it best.
            self._switch_layout(detect_source_layout(reverted, usable, active_id))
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
        self._switch_layout(target)
        return True

    def _switch_layout(self, layout: KeyboardLayout | None) -> None:
        if layout is None or layout.windows_klid is None:
            return
        if not self._deps.settings_store.load().switch_layout_after_conversion:
            return
        if not self._deps.layout_switcher.activate(layout.windows_klid):
            logger.info("could not switch the keyboard layout to %s", layout.layout_id)

    def _copy_selection(self, copy_timeout: float | None = None) -> tuple[str | None, bool]:
        access_timeout = self._deps.timing.clipboard_access_timeout_seconds
        if copy_timeout is None:
            copy_timeout = self._deps.timing.copy_timeout_seconds
        before_sequence = self._with_clipboard_retry(
            self._deps.clipboard.sequence_number,
            access_timeout,
        )
        self._deps.input_injector.copy()
        if not self._wait_for_sequence_change(before_sequence, copy_timeout):
            return None, False
        copied = self._with_clipboard_retry(
            self._deps.clipboard.read_text,
            access_timeout,
        )
        return copied, True

    def _wait_for_sequence_change(self, before_sequence: int, timeout_seconds: float) -> bool:
        deadline = self._deps.clock() + max(0.0, timeout_seconds)
        poll_interval = max(0.0, self._deps.timing.clipboard_poll_seconds)
        last_held_error: ClipboardHeldError | None = None
        while True:
            try:
                current = self._deps.clipboard.sequence_number()
                last_held_error = None
            except ClipboardHeldError as error:
                last_held_error = error
            else:
                if current != before_sequence:
                    return True
            now = self._deps.clock()
            if now >= deadline:
                if last_held_error is not None:
                    raise last_held_error
                return False
            wait = min(poll_interval, deadline - now) if poll_interval > 0 else deadline - now
            if wait <= 0:
                return False
            self._deps.sleep(wait)
            if self._deps.clock() <= now:
                return False

    def _with_clipboard_retry(self, operation: Callable[[], _T], timeout_seconds: float) -> _T:
        deadline = self._deps.clock() + max(0.0, timeout_seconds)
        poll_interval = max(0.0, self._deps.timing.clipboard_poll_seconds)
        while True:
            try:
                return operation()
            except ClipboardHeldError:
                now = self._deps.clock()
                if now >= deadline:
                    raise
                wait = min(poll_interval, deadline - now) if poll_interval > 0 else deadline - now
                if wait <= 0:
                    raise
                self._deps.sleep(wait)
                if self._deps.clock() <= now:
                    raise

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
        access_timeout = self._deps.timing.clipboard_access_timeout_seconds
        self._with_clipboard_retry(
            lambda: self._deps.clipboard.write_text(replacement),
            access_timeout,
        )
        self._deps.input_injector.paste()
        self._deps.sleep(self._deps.timing.paste_settle_seconds)
        try:
            self._select_pasted_text(replacement)
        except PlatformError as error:
            # The replacement is already pasted and recorded; only the revert by a second
            # press is lost, so the fix still counts as done.
            logger.warning("could not select the pasted text again: %s", error)
        finally:
            self._restore_clipboard(previous_clipboard)

    def _select_pasted_text(self, pasted: str) -> None:
        # Shift+Left moves back over the text in a left-to-right paragraph but forward in a
        # right-to-left one, whose direction is not visible from outside the control. Each
        # attempt is checked with a copy and undone when it selected anything else, so the
        # next press never finds text the user did not select.
        steps = caret_steps(pasted)
        if not 0 < steps <= MAX_RESELECT_STEPS:
            logger.info("pasted text of %d caret steps is not selected again", steps)
            return
        for direction in (CaretDirection.LEFT, CaretDirection.RIGHT):
            self._deps.input_injector.extend_selection(direction, steps)
            selected, _ = self._copy_selection(self._deps.timing.reselect_copy_timeout_seconds)
            if selected is not None and _same_text(selected, pasted):
                return
            if selected:
                # The keys moved at most ``steps`` stops; fewer when they reached the end of the
                # text. Editors that copy a whole line with the selection report more.
                self._deps.input_injector.extend_selection(
                    _OPPOSITE[direction], min(steps, caret_steps(selected))
                )
        logger.info("could not select the pasted text again; select it to revert with the hotkey")

    def _restore_clipboard(self, previous_clipboard: str | None) -> None:
        access_timeout = self._deps.timing.clipboard_access_timeout_seconds
        if previous_clipboard is not None:
            self._with_clipboard_retry(
                lambda: self._deps.clipboard.write_text(previous_clipboard),
                access_timeout,
            )
        else:
            self._with_clipboard_retry(self._deps.clipboard.clear, access_timeout)


def _same_text(copied: str, pasted: str) -> bool:
    # Editors store line breaks in their own convention and copy them back that way.
    return _unify_line_breaks(copied) == _unify_line_breaks(pasted)


def _unify_line_breaks(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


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
