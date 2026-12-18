"""Desktop flow for typing, pre-shaping and pasting Arabic-script text via an input box."""

import logging
import time
from collections.abc import Callable
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import TypeVar

from sahh.core.fixer import Fixer
from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.ports import (
    ClipboardBackend,
    FocusTracker,
    InputBox,
    InputInjector,
    Notifier,
    SettingsStore,
)
from sahh.core.shaping import ShapingMode
from sahh.errors import ClipboardHeldError, InputInjectionError, PlatformError

logger = logging.getLogger(__name__)

NOTIFICATION_TITLE = "Sahh"
PASTE_FALLBACK_MESSAGE = (
    "Could not paste into the target window; the shaped text was left on the clipboard "
    "for manual pasting."
)
DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS = 1.0
DEFAULT_CLIPBOARD_POLL_SECONDS = 0.01
DEFAULT_FOCUS_SETTLE_SECONDS = 0.03
DEFAULT_PASTE_SETTLE_SECONDS = 0.15
ModeFixerProvider = Callable[[ShapingMode], Fixer]
SuspendHook = Callable[[], AbstractContextManager[None]]
_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class InputBoxTiming:
    """Bounded timeouts and settle delays around focus restoration and clipboard paste."""

    clipboard_access_timeout_seconds: float = DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS
    clipboard_poll_seconds: float = DEFAULT_CLIPBOARD_POLL_SECONDS
    focus_settle_seconds: float = DEFAULT_FOCUS_SETTLE_SECONDS
    paste_settle_seconds: float = DEFAULT_PASTE_SETTLE_SECONDS


@dataclass(frozen=True, slots=True)
class InputBoxDependencies:
    """Ports and services wired into ``InputBoxService``."""

    fixer_for_mode: ModeFixerProvider
    clipboard: ClipboardBackend
    input_injector: InputInjector
    focus_tracker: FocusTracker
    input_box: InputBox
    notifier: Notifier
    history: FixHistory
    settings_store: SettingsStore
    suspend_clipboard_repair: SuspendHook = nullcontext
    timing: InputBoxTiming = InputBoxTiming()
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic


class InputBoxService:
    """Opens the pre-shaping input box, shapes submitted text and pastes it into the origin."""

    def __init__(self, dependencies: InputBoxDependencies) -> None:
        """Create a pre-shaping input box service."""
        self._deps = dependencies
        self._origin_window: int | None = None
        self._open = False

    def trigger(self) -> None:
        """Capture foreground focus (when closed) and open or focus the input box."""
        if not self._open:
            self._origin_window = self._deps.focus_tracker.capture_focus()
            self._open = True
        self._deps.input_box.open(
            on_submit=self._handle_submit,
            on_cancel=self._handle_cancel,
        )

    def close(self) -> None:
        """Close the input box during shutdown without pasting or restoring focus."""
        self._open = False
        self._origin_window = None
        self._deps.input_box.close()

    def _handle_cancel(self) -> None:
        origin = self._origin_window
        self._origin_window = None
        self._open = False
        if origin is not None:
            self._deps.focus_tracker.restore_focus(origin)
        logger.info("input box cancelled")

    def _handle_submit(self, text: str) -> None:
        origin = self._origin_window
        self._origin_window = None
        self._open = False
        if not text.strip():
            if origin is not None:
                self._deps.focus_tracker.restore_focus(origin)
            logger.info("input box submitted without text; nothing pasted")
            return

        mode = self._deps.settings_store.load().input_box_mode
        fixer = self._deps.fixer_for_mode(mode)
        detection = fixer.detect(text)
        shaped = fixer.fix(text)
        record = FixRecord(
            fixer_id=fixer.fixer_id,
            original=text,
            fixed=shaped,
            confidence=detection.confidence,
            target=FixTarget.IN_PLACE,
        )

        # Suspension keeps clipboard repair from offering or undoing the temporary shaped write
        # while leaving clipboard monitoring active during typing (docs/adr/0021, docs/adr/0022).
        with self._deps.suspend_clipboard_repair():
            try:
                self._paste_or_fallback(record, mode, origin)
            except ClipboardHeldError as error:
                self._report_held_clipboard(error)
            except PlatformError as error:
                logger.warning("input box could not access clipboard: %s", error)
                self._deps.notifier.notify(NOTIFICATION_TITLE, str(error))

    def _paste_or_fallback(
        self,
        record: FixRecord,
        mode: ShapingMode,
        origin_window: int | None,
    ) -> None:
        shaped = record.fixed
        access_timeout = self._deps.timing.clipboard_access_timeout_seconds
        previous_clipboard = self._with_clipboard_retry(
            self._deps.clipboard.snapshot,
            access_timeout,
        )
        self._with_clipboard_retry(
            lambda: self._deps.clipboard.write_text(shaped),
            access_timeout,
        )
        self._deps.history.record(record)

        if origin_window is None or not self._deps.focus_tracker.restore_focus(origin_window):
            logger.warning(
                "target window could not be focused; leaving shaped text (%d characters) on "
                "clipboard",
                len(shaped),
            )
            self._deps.notifier.notify(NOTIFICATION_TITLE, PASTE_FALLBACK_MESSAGE)
            return

        self._deps.sleep(self._deps.timing.focus_settle_seconds)
        try:
            self._deps.input_injector.paste()
        except InputInjectionError as error:
            logger.warning(
                "synthesized paste was blocked (%s); leaving shaped text (%d characters) on "
                "clipboard",
                error,
                len(shaped),
            )
            self._deps.notifier.notify(NOTIFICATION_TITLE, PASTE_FALLBACK_MESSAGE)
            return

        self._deps.sleep(self._deps.timing.paste_settle_seconds)
        self._with_clipboard_retry(
            lambda: self._deps.clipboard.restore(previous_clipboard),
            access_timeout,
        )
        logger.info("pasted pre-shaped text (%d characters, mode=%s)", len(shaped), mode.value)

    def _report_held_clipboard(self, error: ClipboardHeldError) -> None:
        window_hex = f"0x{error.owner_window:x}" if error.owner_window is not None else "unknown"
        logger.warning(
            "clipboard stayed held past timeout (owner_pid=%s, owner_window=%s): %s",
            error.owner_pid if error.owner_pid is not None else "unknown",
            window_hex,
            error,
        )
        self._deps.notifier.notify(NOTIFICATION_TITLE, str(error))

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
