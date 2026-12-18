import logging
from dataclasses import dataclass, field

import pytest

from sahh.core.clipboard_repair import ClipboardRepairDependencies, ClipboardRepairService
from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
from sahh.core.detection import Detection
from sahh.core.fixer import Fixer
from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.input_box import InputBoxDependencies, InputBoxService, InputBoxTiming
from sahh.core.policy import ClipboardMode
from sahh.core.ports import InputBox
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.core.undo import UndoService
from sahh.errors import ClipboardHeldError, InputInjectionError
from tests.core.fakes import (
    FakeClipboard,
    FakeClipboardWatcher,
    FakeInputBox,
    FakeRepairPrompt,
    text_entry,
)
from tests.core.test_hotkey_manager import FakeNotifier, FakeSettingsStore


@dataclass(frozen=True)
class _FakeModeShaper:
    mode: ShapingMode
    fixer_id: str = "preshape"

    def detect(self, text: str) -> Detection:
        arabic = [ch for ch in text if "\u0600" <= ch <= "\u06ff"]
        if not arabic:
            return Detection.none("no script letters")
        return Detection(1.0, f"{len(arabic)} script letters")

    def fix(self, text: str) -> str:
        lines = text.split("\n")
        if self.mode is ShapingMode.SHAPE_ONLY:
            return "\n".join(f"shaped({line})" for line in lines)
        return "\n".join(f"visual({line[::-1]})" for line in lines)


@dataclass(frozen=True)
class _RevertingRepairFixer:
    """Simulates baked_repair detecting shaped output with 1.0 confidence if not suspended."""

    fixer_id: str = "baked_repair"

    def detect(self, text: str) -> Detection:
        if text.startswith(("visual(", "shaped(")):
            return Detection(1.0, "shaped forms detected")
        return Detection.none("clean")

    def fix(self, text: str) -> str:
        return f"REPAIRED:{text}"


@dataclass
class _FakeClock:
    current: float = 0.0
    slept: list[float] = field(default_factory=list)

    def now(self) -> float:
        return self.current

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.current += seconds


class _HoldableClipboard(FakeClipboard):
    def __init__(self) -> None:
        super().__init__()
        self.hold_snapshots = 0
        self.hold_writes = 0
        self.hold_restores = 0
        self.owner_pid: int | None = 4242
        self.owner_window: int | None = 0xBEEF
        self.on_changed: list[object] = []

    def snapshot(self) -> ClipboardSnapshot:
        if self.hold_snapshots > 0:
            self.hold_snapshots -= 1
            raise ClipboardHeldError(self.owner_pid, self.owner_window)
        return super().snapshot()

    def write_text(self, text: str) -> None:
        if self.hold_writes > 0:
            self.hold_writes -= 1
            raise ClipboardHeldError(self.owner_pid, self.owner_window)
        super().write_text(text)
        for listener in self.on_changed:
            if callable(listener):
                listener()

    def restore(self, snapshot: ClipboardSnapshot) -> None:
        if self.hold_restores > 0:
            self.hold_restores -= 1
            raise ClipboardHeldError(self.owner_pid, self.owner_window)
        super().restore(snapshot)
        for listener in self.on_changed:
            if callable(listener):
                listener()


@dataclass
class _FakeFocusTracker:
    active_window: int | None = 101
    allow_restore: bool = True
    events: list[str] = field(default_factory=list)

    def capture_focus(self) -> int | None:
        self.events.append(f"capture:{self.active_window}")
        return self.active_window

    def restore_focus(self, window: int) -> bool:
        self.events.append(f"restore:{window}")
        if not self.allow_restore:
            return False
        self.active_window = window
        return True


@dataclass
class _FakePasteInjector:
    clipboard: FakeClipboard
    focus: _FakeFocusTracker
    fail_paste: bool = False
    pasted: list[tuple[int | None, str | None]] = field(default_factory=list)

    def copy(self) -> None:
        return None

    def paste(self) -> None:
        self.focus.events.append("paste")
        if self.fail_paste:
            raise InputInjectionError(requested=4, inserted=0)
        self.pasted.append((self.focus.active_window, self.clipboard.read_text()))


def _fixer_for_mode(mode: ShapingMode) -> Fixer:
    return _FakeModeShaper(mode)


def _build_harness(
    *,
    settings: AppSettings | None = None,
    active_window: int | None = 101,
    allow_restore: bool = True,
    fail_paste: bool = False,
) -> tuple[
    InputBoxService,
    _HoldableClipboard,
    _FakeFocusTracker,
    _FakePasteInjector,
    FakeInputBox,
    FakeNotifier,
    FixHistory,
    FakeSettingsStore,
    _FakeClock,
]:
    clock = _FakeClock()
    clipboard = _HoldableClipboard()
    focus = _FakeFocusTracker(active_window=active_window, allow_restore=allow_restore)
    injector = _FakePasteInjector(clipboard=clipboard, focus=focus, fail_paste=fail_paste)
    box = FakeInputBox()
    notifier = FakeNotifier()
    history = FixHistory()
    store = FakeSettingsStore(settings or AppSettings())
    service = InputBoxService(
        InputBoxDependencies(
            fixer_for_mode=_fixer_for_mode,
            clipboard=clipboard,
            input_injector=injector,
            focus_tracker=focus,
            input_box=box,
            notifier=notifier,
            history=history,
            settings_store=store,
            timing=InputBoxTiming(
                clipboard_access_timeout_seconds=0.05,
                clipboard_poll_seconds=0.01,
                focus_settle_seconds=0.03,
                paste_settle_seconds=0.15,
            ),
            sleep=clock.sleep,
            clock=clock.now,
        )
    )
    return service, clipboard, focus, injector, box, notifier, history, store, clock


def test_fake_input_box_satisfies_the_port() -> None:
    assert isinstance(FakeInputBox(), InputBox)


def test_shapes_multiline_text_pastes_restores_full_snapshot_and_records_in_place_fix(
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, clipboard, focus, injector, box, notifier, history, store, clock = _build_harness()
    image_entry = ClipboardEntry(8, None, b"\x89PNG-image-bytes")
    clipboard.copy_formats_from_another_application(text_entry("keep text"), image_entry)
    before_snapshot = clipboard.snapshot()

    service.trigger()
    # Once the input box becomes the OS foreground window (999), pressing the hotkey again
    # while open must focus the existing box without overwriting origin_window (101).
    focus.active_window = 999
    service.trigger()
    assert box.open_calls == 2
    assert focus.events == ["capture:101"]

    typed_text = "مرحبا\nبالعالم"
    with caplog.at_level(logging.INFO):
        box.submit(typed_text)

    assert injector.pasted == [(101, "visual(ابحرم)\nvisual(ملاعلاب)")]
    assert focus.events == ["capture:101", "restore:101", "paste"]
    assert clock.slept == [0.03, 0.15]
    assert clipboard.snapshot() == before_snapshot
    assert clipboard.holds_own_text()
    assert notifier.messages == []
    assert history.entries() == (
        FixRecord(
            fixer_id="preshape",
            original=typed_text,
            fixed="visual(ابحرم)\nvisual(ملاعلاب)",
            confidence=1.0,
            target=FixTarget.IN_PLACE,
        ),
    )
    assert "مرحبا" not in caplog.text
    assert "ابحرم" not in caplog.text

    # Switching to shape_only in Settings takes effect on the very next use without restarting.
    store.save(AppSettings(input_box_mode=ShapingMode.SHAPE_ONLY))
    service.trigger()
    box.submit("سلام")
    assert injector.pasted[-1] == (101, "shaped(سلام)")


def test_paste_runs_inside_clipboard_repair_suspended_so_watcher_never_reacts() -> None:
    clock = _FakeClock()
    clipboard = _HoldableClipboard()
    watcher = FakeClipboardWatcher()
    prompt = FakeRepairPrompt()
    notifier = FakeNotifier()
    history = FixHistory()
    store = FakeSettingsStore(AppSettings(clipboard_mode=ClipboardMode.AUTO_FIX))
    repair_service = ClipboardRepairService(
        ClipboardRepairDependencies(
            clipboard=clipboard,
            watcher=watcher,
            fixer=_RevertingRepairFixer(),
            history=history,
            undo_service=UndoService(history, clipboard),
            settings_store=store,
            prompt=prompt,
            notifier=notifier,
        )
    )
    repair_service.start()
    clipboard.on_changed.append(watcher.emit)

    focus = _FakeFocusTracker(active_window=202)
    injector = _FakePasteInjector(clipboard=clipboard, focus=focus)
    box = FakeInputBox()
    service = InputBoxService(
        InputBoxDependencies(
            fixer_for_mode=_fixer_for_mode,
            clipboard=clipboard,
            input_injector=injector,
            focus_tracker=focus,
            input_box=box,
            notifier=notifier,
            history=history,
            settings_store=store,
            suspend_clipboard_repair=repair_service.suspended,
            sleep=clock.sleep,
            clock=clock.now,
        )
    )

    service.trigger()
    box.submit("مرحبا")

    assert injector.pasted == [(202, "visual(ابحرم)")]
    assert prompt.shown == []
    assert [entry.fixer_id for entry in history.entries()] == ["preshape"]


def test_cancel_and_blank_submit_restore_focus_without_touching_clipboard_or_history() -> None:
    service, clipboard, focus, injector, box, notifier, history, *_ = _build_harness()
    clipboard.copy_from_another_application("untouched")
    initial_sequence = clipboard.sequence_number()

    service.trigger()
    box.cancel()
    assert focus.events == ["capture:101", "restore:101"]

    service.trigger()
    box.submit("   \n  ")
    assert focus.events == ["capture:101", "restore:101", "capture:101", "restore:101"]
    assert injector.pasted == []
    assert clipboard.read_text() == "untouched"
    assert clipboard.sequence_number() == initial_sequence
    assert len(history) == 0
    assert notifier.messages == []

    service.trigger()
    service.close()
    assert not box.is_open
    assert box.close_calls == 1


@pytest.mark.parametrize(
    ("active_window", "allow_restore", "fail_paste"),
    [
        (None, True, False),
        (101, False, False),
        (101, True, True),
    ],
)
def test_leaves_shaped_text_on_clipboard_and_notifies_when_paste_cannot_reach_target(
    active_window: int | None,
    allow_restore: bool,
    fail_paste: bool,
) -> None:
    service, clipboard, _focus, injector, box, notifier, history, *_ = _build_harness(
        active_window=active_window,
        allow_restore=allow_restore,
        fail_paste=fail_paste,
    )
    clipboard.copy_from_another_application("previous text")

    service.trigger()
    box.submit("مرحبا")

    assert injector.pasted == []
    assert clipboard.read_text() == "visual(ابحرم)"
    assert clipboard.holds_own_text()
    assert len(notifier.messages) == 1
    assert "clipboard" in notifier.messages[0][1].lower()
    assert len(history) == 1
    assert history.entries()[0].target is FixTarget.IN_PLACE


def test_retries_transient_held_clipboard_and_reports_persistent_clipboard_lock(
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, clipboard, _focus, injector, box, notifier, history, *_ = _build_harness()
    clipboard.copy_from_another_application("keep me")
    clipboard.hold_snapshots = 2
    clipboard.hold_writes = 2
    clipboard.hold_restores = 2

    service.trigger()
    box.submit("مرحبا")

    assert injector.pasted == [(101, "visual(ابحرم)")]
    assert clipboard.read_text() == "keep me"
    assert notifier.messages == []
    assert len(history) == 1

    # Persistent lock past timeout notifies cleanly without crashing.
    clipboard.hold_snapshots = 99
    service.trigger()
    with caplog.at_level(logging.WARNING):
        box.submit("مرحبا")
    assert len(notifier.messages) == 1
    assert "4242" in caplog.text
    assert "0xbeef" in caplog.text
