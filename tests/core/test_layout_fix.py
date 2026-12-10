import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.caret import CaretDirection, caret_steps, code_point_caret_steps
from sahh.core.history import FixHistory, FixRecord
from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.layout_fix import (
    DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS,
    DEFAULT_CLIPBOARD_POLL_SECONDS,
    DEFAULT_COPY_TIMEOUT_SECONDS,
    KEY_RELEASE_POLL_SECONDS,
    KEY_RELEASE_TIMEOUT_SECONDS,
    MAX_RESELECT_STEPS,
    LayoutFixDependencies,
    LayoutFixService,
    LayoutFixTiming,
    detect_source_layout,
)
from sahh.core.settings import AppSettings
from sahh.core.undo import UndoService
from sahh.errors import ClipboardHeldError, InputInjectionError
from sahh.fixers.layout_swap import LayoutConversion
from tests.core.fakes import FakeClipboard

LATIN_LAYOUT = KeyboardLayout(
    "lat",
    {"en": "Latin"},
    {
        KeyStroke("E00", 1): "`",
        KeyStroke("E01", 1): "1",
        KeyStroke("D01", 1): "q",
        KeyStroke("D01", 2): "Q",
        KeyStroke("D02", 1): "w",
        KeyStroke("D02", 2): "W",
        KeyStroke("C01", 1): "a",
        KeyStroke("C02", 1): "s",
    },
    windows_klid="00000409",
)
FIRST_ALT_LAYOUT = KeyboardLayout(
    "alt-one",
    {"en": "Alt One"},
    {
        KeyStroke("E00", 1): "\u0630",
        KeyStroke("E01", 1): "1",
        KeyStroke("D01", 1): "\u0636",
        KeyStroke("D01", 2): "\u064e",
        KeyStroke("D02", 1): "\u0635",
        KeyStroke("D02", 2): "\u0650",
        KeyStroke("C01", 1): "\u0634",
        KeyStroke("C02", 1): "\u0633",
    },
    windows_klid="00000401",
)
SECOND_ALT_LAYOUT = KeyboardLayout(
    "alt-two",
    {"en": "Alt Two"},
    {
        KeyStroke("E00", 1): "<",
        KeyStroke("E01", 1): "1",
        KeyStroke("D01", 1): "\u03b1",
        KeyStroke("D02", 1): "\u03b2",
        KeyStroke("C01", 1): "\u03b3",
        KeyStroke("C02", 1): "\u03b4",
    },
    windows_klid="00000408",
)


def _convert(source: KeyboardLayout, target: KeyboardLayout, text: str) -> str:
    return LayoutConversion(source, target).convert(text)


@dataclass
class FakeClock:
    """Deterministic virtual clock driven by ``sleep`` with scheduled tasks."""

    current: float = 0.0
    _scheduled: list[tuple[float, Callable[[], None]]] = field(default_factory=list)

    def now(self) -> float:
        return self.current

    def schedule_after(self, delay: float, action: Callable[[], None]) -> None:
        self._scheduled.append((self.current + delay, action))

    def sleep(self, seconds: float) -> None:
        self.current += seconds
        pending: list[tuple[float, Callable[[], None]]] = []
        ready: list[Callable[[], None]] = []
        for due, action in self._scheduled:
            if due <= self.current + 1e-9:
                ready.append(action)
            else:
                pending.append((due, action))
        self._scheduled = pending
        for action in ready:
            action()


class SimulatedClipboard(FakeClipboard):
    """``FakeClipboard`` that can simulate transient or stuck held-clipboard locks."""

    def __init__(
        self,
        *,
        owner_pid: int | None = 4880,
        owner_window: int | None = 0x3010,
    ) -> None:
        super().__init__()
        self.owner_pid = owner_pid
        self.owner_window = owner_window
        self.held_sequence_polls = 0
        self.held_reads = 0
        self.held_writes = 0
        self.read_calls = 0

    def sequence_number(self) -> int:
        if self.held_sequence_polls > 0:
            self.held_sequence_polls -= 1
            raise ClipboardHeldError(owner_pid=self.owner_pid, owner_window=self.owner_window)
        return super().sequence_number()

    def read_text(self) -> str | None:
        self.read_calls += 1
        if self.held_reads > 0:
            self.held_reads -= 1
            raise ClipboardHeldError(owner_pid=self.owner_pid, owner_window=self.owner_window)
        return super().read_text()

    def peek_text(self) -> str | None:
        return super().read_text()

    def write_text(self, text: str) -> None:
        if self.held_writes > 0:
            self.held_writes -= 1
            raise ClipboardHeldError(owner_pid=self.owner_pid, owner_window=self.owner_window)
        super().write_text(text)

    def clear(self) -> None:
        if self.held_writes > 0:
            self.held_writes -= 1
            raise ClipboardHeldError(owner_pid=self.owner_pid, owner_window=self.owner_window)
        super().clear()


@dataclass
class FakeEditorInputInjector:
    """Simulates a focused text field against ``SimulatedClipboard``.

    The field holds ``document`` with a selection from ``anchor`` to the caret at ``active``.
    Pasting leaves the caret after the pasted text with nothing selected, as Notepad does.
    Shift with an arrow key moves the caret one grapheme cluster at a time, CRLF included;
    in a right-to-left paragraph Shift+Left moves forward, as in Word and Chromium.
    """

    clipboard: SimulatedClipboard
    clock: FakeClock
    document: str = ""
    anchor: int = 0
    active: int = 0
    rtl_paragraph: bool = False
    code_point_caret: bool = False
    ignores_selection_keys: bool = False
    copy_delay: float = 0.0
    copy_never_arrives: bool = False
    copy_clears_clipboard: bool = False
    hold_sequence_polls_after_copy: int = 0
    hold_reads_after_copy: int = 0
    hold_writes_after_paste: int = 0
    fail_copy: bool = False
    fail_paste: bool = False
    events: list[str] = field(default_factory=list)

    @property
    def selection(self) -> str:
        start, end = sorted((self.anchor, self.active))
        return self.document[start:end]

    @selection.setter
    def selection(self, text: str) -> None:
        self.document, self.anchor, self.active = text, 0, len(text)

    def copy(self) -> None:
        self.events.append("copy")
        if self.fail_copy:
            raise InputInjectionError(requested=4, inserted=0)
        if self.copy_clears_clipboard:
            self.clipboard.clear()
            return
        if self.copy_never_arrives or not self.selection:
            return
        self.clipboard.held_sequence_polls += self.hold_sequence_polls_after_copy
        copied_text = self.selection

        def perform_copy() -> None:
            self.clipboard.copy_from_another_application(copied_text)
            self.clipboard.held_reads += self.hold_reads_after_copy

        if self.copy_delay > 0:
            self.clock.schedule_after(self.copy_delay, perform_copy)
        else:
            perform_copy()

    def paste(self) -> None:
        self.events.append("paste")
        if self.fail_paste:
            raise InputInjectionError(requested=4, inserted=0)
        pasted = self.clipboard.peek_text()
        if pasted is not None:
            start, end = sorted((self.anchor, self.active))
            self.document = self.document[:start] + pasted + self.document[end:]
            self.anchor = self.active = start + len(pasted)
        self.clipboard.held_writes += self.hold_writes_after_paste

    def extend_selection(self, direction: CaretDirection, steps: int) -> None:
        self.events.append(f"extend:{direction.value}:{steps}")
        if self.ignores_selection_keys:
            return
        backward = (direction is CaretDirection.LEFT) != self.rtl_paragraph
        stops = self._stops()
        for _ in range(steps):
            if backward:
                self.active = max((stop for stop in stops if stop < self.active), default=0)
            else:
                self.active = min(
                    (stop for stop in stops if stop > self.active), default=self.active
                )

    def _stops(self) -> list[int]:
        # Chromium and Win32 EDIT stop between grapheme clusters; RichEdit (Windows 11 Notepad)
        # and Word stop at every code point except inside CRLF.
        measure = code_point_caret_steps if self.code_point_caret else caret_steps
        whole = measure(self.document)
        return [
            index
            for index in range(len(self.document) + 1)
            if measure(self.document[:index]) + measure(self.document[index:]) == whole
        ]


@dataclass
class FakeLayoutProvider:
    """Installed and active layouts; ``activate`` switches the active one like the OS does."""

    installed: tuple[str, ...] = ("00000409", "00000401")
    active: str | None = "00000409"
    accepts_switch: bool = True
    activated: list[str] = field(default_factory=list)

    def activate(self, system_layout_id: str) -> bool:
        self.activated.append(system_layout_id)
        if self.accepts_switch:
            self.active = system_layout_id
        return self.accepts_switch

    def installed_layout_ids(self) -> tuple[str, ...]:
        return self.installed

    def active_layout_id(self) -> str | None:
        return self.active


@dataclass
class FakeFocusTracker:
    current_window: int | None = 101
    events: list[str] = field(default_factory=list)

    def capture_focus(self) -> int | None:
        self.events.append(f"capture:{self.current_window}")
        return self.current_window

    def restore_focus(self, window: int) -> bool:
        self.events.append(f"restore:{window}")
        self.current_window = window
        return True


@dataclass
class FakeTargetPicker:
    choices: list[str | None] = field(default_factory=list)
    seen_candidates: list[list[str]] = field(default_factory=list)
    events: list[str] = field(default_factory=list)

    def choose_target(self, candidates: Sequence[KeyboardLayout]) -> KeyboardLayout | None:
        ids = [layout.layout_id for layout in candidates]
        self.seen_candidates.append(ids)
        self.events.append(f"pick:{','.join(ids)}")
        wanted = self.choices.pop(0) if self.choices else ids[0]
        if wanted is None:
            return None
        return next(layout for layout in candidates if layout.layout_id == wanted)


@dataclass
class FakeKeyState:
    """Reports the hotkey's keys as held for ``held_polls`` polls, or forever when ``None``."""

    held_polls: int | None = 0
    events: list[str] = field(default_factory=list)
    queried: list[Hotkey] = field(default_factory=list)

    def held_keys(self, hotkey: Hotkey) -> tuple[str, ...]:
        self.queried.append(hotkey)
        if self.held_polls is None or self.held_polls > 0:
            if self.held_polls is not None:
                self.held_polls -= 1
            self.events.append("held")
            return ("Ctrl", "Backquote")
        self.events.append("released")
        return ()


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


@dataclass
class HarnessExtras:
    """Doubles that only some tests configure."""

    key_state: FakeKeyState = field(default_factory=FakeKeyState)
    settings: FakeSettingsStore = field(default_factory=FakeSettingsStore)


@dataclass
class FakeNotifier:
    messages: list[tuple[str, str]] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        self.messages.append((title, message))


def _build_harness(
    *,
    selection: str = "",
    previous_clipboard: str | None = "saved clipboard",
    layouts: FakeLayoutProvider | None = None,
    choices: list[str | None] | None = None,
    extras: HarnessExtras | None = None,
) -> tuple[
    LayoutFixService,
    SimulatedClipboard,
    FakeEditorInputInjector,
    FakeFocusTracker,
    FakeTargetPicker,
    FakeNotifier,
    FixHistory,
]:
    clock = FakeClock()
    clipboard = SimulatedClipboard()
    if previous_clipboard is not None:
        clipboard.copy_from_another_application(previous_clipboard)
    shared_timeline: list[str] = []
    injector = FakeEditorInputInjector(
        clipboard=clipboard,
        clock=clock,
        events=shared_timeline,
    )
    injector.selection = selection
    focus = FakeFocusTracker(events=shared_timeline)
    picker = FakeTargetPicker(choices=list(choices or []), events=shared_timeline)
    notifier = FakeNotifier()
    history = FixHistory()
    undo = UndoService(history, clipboard)
    configured = extras if extras is not None else HarnessExtras()
    configured.key_state.events = shared_timeline
    layout_provider = layouts if layouts is not None else FakeLayoutProvider()
    deps = LayoutFixDependencies(
        pack_layouts=(LATIN_LAYOUT, FIRST_ALT_LAYOUT, SECOND_ALT_LAYOUT),
        layout_provider=layout_provider,
        clipboard=clipboard,
        input_injector=injector,
        focus_tracker=focus,
        target_picker=picker,
        notifier=notifier,
        history=history,
        undo_service=undo,
        converter=_convert,
        key_state=configured.key_state,
        layout_switcher=layout_provider,
        settings_store=configured.settings,
        timing=LayoutFixTiming(
            copy_timeout_seconds=DEFAULT_COPY_TIMEOUT_SECONDS,
            clipboard_access_timeout_seconds=DEFAULT_CLIPBOARD_ACCESS_TIMEOUT_SECONDS,
            clipboard_poll_seconds=DEFAULT_CLIPBOARD_POLL_SECONDS,
            paste_settle_seconds=0.0,
            focus_settle_seconds=0.0,
        ),
        sleep=clock.sleep,
        clock=clock.now,
    )
    return LayoutFixService(deps), clipboard, injector, focus, picker, notifier, history


def test_two_layouts_convert_directly_record_history_and_restore_tagged_clipboard() -> None:
    service, clipboard, injector, _focus, picker, notifier, history = _build_harness(
        selection="qwas", previous_clipboard="keep me"
    )

    assert service.trigger()
    assert injector.selection == "\u0636\u0635\u0634\u0633"
    assert picker.seen_candidates == []
    assert notifier.messages == []
    assert clipboard.read_text() == "keep me"
    assert clipboard.holds_own_text()
    assert len(history) == 1
    latest = history.latest()
    assert latest is not None
    assert latest.fixer_id == "layout_swap"
    assert latest.original == "qwas"
    assert latest.fixed == "\u0636\u0635\u0634\u0633"


def test_pressing_hotkey_again_on_converted_selection_restores_original() -> None:
    service, clipboard, injector, *_ = _build_harness(selection="qwas", previous_clipboard=None)

    assert service.trigger()
    assert injector.selection == "\u0636\u0635\u0634\u0633"
    assert clipboard.read_text() is None

    assert service.trigger()
    assert injector.selection == "qwas"
    assert clipboard.read_text() is None


def test_three_layouts_order_recent_target_first_and_restore_focus_before_paste() -> None:
    service, clipboard, injector, focus, picker, *_ = _build_harness(
        selection="qw",
        layouts=FakeLayoutProvider(installed=("00000409", "00000401", "00000408")),
        choices=["alt-two", "alt-one"],
    )

    assert service.trigger()
    assert injector.selection == "\u03b1\u03b2"
    assert picker.seen_candidates[0] == ["alt-one", "alt-two"]
    # Copy runs before showing the popup, focus is restored after picking and before pasting.
    assert focus.events == [
        "capture:101",
        "copy",
        "pick:alt-one,alt-two",
        "restore:101",
        "paste",
        "extend:left:2",
        "copy",
    ]
    assert clipboard.read_text() == "saved clipboard"

    # Second conversion starts with the most recently chosen target ("alt-two") first.
    injector.selection = "as"
    assert service.trigger()
    assert picker.seen_candidates[1] == ["alt-two", "alt-one"]
    assert injector.selection == "\u0634\u0633"


def test_cancelling_three_layout_popup_restores_clipboard_and_focus_without_pasting() -> None:
    service, clipboard, injector, focus, _picker, _notifier, history = _build_harness(
        selection="qw",
        layouts=FakeLayoutProvider(installed=("00000409", "00000401", "00000408")),
        choices=[None],
    )

    assert not service.trigger()
    assert injector.selection == "qw"
    assert "paste" not in focus.events
    assert focus.events[-1] == "restore:101"
    assert clipboard.read_text() == "saved clipboard"
    assert len(history) == 0


def test_foreground_active_layout_breaks_ties_between_layouts() -> None:
    # "q\u0636" has 1 character on Latin and 1 on Alt One; active layout "00000401" (Alt One)
    # wins the tie and converts "\u0636" to "q".
    service, _clipboard, injector, *_ = _build_harness(
        selection="q\u0636",
        layouts=FakeLayoutProvider(installed=("00000409", "00000401"), active="00000401"),
    )
    assert service.trigger()
    assert injector.selection == "qq"


def test_partial_tie_across_three_layouts_without_active_tie_breaker_returns_none() -> None:
    azerty_like = KeyboardLayout(
        "lat-azerty",
        {"en": "Latin AZERTY"},
        {KeyStroke("D01", 1): "a", KeyStroke("C01", 1): "q"},
        windows_klid="0000040c",
    )
    usable = (LATIN_LAYOUT, azerty_like, FIRST_ALT_LAYOUT)
    assert detect_source_layout("qa", usable, active_system_id="00000401") is None
    assert detect_source_layout("qa", usable, active_system_id="0000040c") == azerty_like


def test_fewer_than_two_usable_layouts_logs_unbacked_layouts_and_notifies_user(
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, _clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="qw",
        layouts=FakeLayoutProvider(installed=("00000409", "0000040c")),
    )
    with caplog.at_level(logging.INFO, logger="sahh.core.layout_fix"):
        assert not service.trigger()

    assert injector.selection == "qw"
    assert any("0000040c" in record.message for record in caplog.records)
    assert len(notifier.messages) == 1


@pytest.mark.parametrize("selection", ["", "   ", "111", "q\u0636"])
def test_empty_unchanged_or_unresolved_tie_selection_does_nothing_and_logs_info(
    selection: str, caplog: pytest.LogCaptureFixture
) -> None:
    service, clipboard, injector, _focus, _picker, notifier, history = _build_harness(
        selection=selection,
        previous_clipboard="untouched",
        layouts=FakeLayoutProvider(active=None),
    )
    with caplog.at_level(logging.INFO, logger="sahh.core.layout_fix"):
        assert not service.trigger()

    assert injector.selection == selection
    assert clipboard.read_text() == "untouched"
    assert notifier.messages == []
    assert len(history) == 0
    assert any(record.levelno == logging.INFO for record in caplog.records)


def test_input_injection_failure_notifies_user_instead_of_crashing() -> None:
    service, _clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="qw"
    )
    injector.fail_copy = True

    assert not service.trigger()
    assert len(notifier.messages) == 1
    assert "elevated window" in notifier.messages[0][1]


def test_waits_for_delayed_sequence_change_before_reading_clipboard() -> None:
    service, clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="qwas",
        previous_clipboard="qwas",
    )
    injector.copy_delay = 0.35

    assert service.trigger()
    assert injector.selection == "\u0636\u0635\u0634\u0633"
    # The copy of the selection and the copy that checks its selection again each wait 0.35 s.
    assert injector.clock.now() == pytest.approx(0.7)
    # Reads: the previous-clipboard snapshot and one read after each sequence change.
    assert clipboard.read_calls == 3
    assert clipboard.read_text() == "qwas"
    assert clipboard.holds_own_text()
    assert notifier.messages == []


def test_retries_held_clipboard_while_waiting_reading_and_restoring() -> None:
    service, clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="qwas",
        previous_clipboard="keep me",
    )
    injector.copy_delay = 0.05
    injector.hold_sequence_polls_after_copy = 2
    injector.hold_reads_after_copy = 4
    injector.hold_writes_after_paste = 3

    assert service.trigger()
    assert injector.selection == "\u0636\u0635\u0634\u0633"
    assert clipboard.read_text() == "keep me"
    assert clipboard.holds_own_text()
    assert notifier.messages == []


def test_sequence_number_never_changing_within_timeout_logs_info_without_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, clipboard, injector, _focus, _picker, notifier, history = _build_harness(
        selection="qwas",
        previous_clipboard="untouched",
    )
    injector.copy_never_arrives = True

    with caplog.at_level(logging.INFO, logger="sahh.core.layout_fix"):
        assert not service.trigger()

    assert injector.clock.now() == pytest.approx(DEFAULT_COPY_TIMEOUT_SECONDS)
    assert injector.selection == "qwas"
    assert clipboard.read_text() == "untouched"
    assert notifier.messages == []
    assert len(history) == 0
    assert any(
        record.levelno == logging.INFO and "no text selected" in record.message
        for record in caplog.records
    )


@pytest.mark.parametrize(
    ("hold_reads", "hold_writes"),
    [
        (500, 0),
        (0, 500),
    ],
)
def test_clipboard_held_past_timeout_logs_owning_process_at_warning(
    hold_reads: int,
    hold_writes: int,
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="qwas",
    )
    clipboard.owner_pid = 9120
    clipboard.owner_window = 0x4020
    injector.hold_reads_after_copy = hold_reads
    injector.hold_writes_after_paste = hold_writes

    with caplog.at_level(logging.WARNING, logger="sahh.core.layout_fix"):
        assert not service.trigger()

    assert len(notifier.messages) == 1
    assert any(
        record.levelno == logging.WARNING
        and "9120" in record.message
        and "0x4020" in record.message
        for record in caplog.records
    )


def test_non_text_copy_that_advances_sequence_restores_previous_clipboard() -> None:
    service, clipboard, injector, _focus, _picker, notifier, _history = _build_harness(
        selection="",
        previous_clipboard="keep me",
    )
    injector.copy_clears_clipboard = True

    assert not service.trigger()
    assert clipboard.read_text() == "keep me"
    assert clipboard.holds_own_text()
    assert notifier.messages == []


def test_clipboard_held_error_formats_partial_owner_fields() -> None:
    assert "PID 500" in str(ClipboardHeldError(owner_pid=500))
    assert "0x1234" in str(ClipboardHeldError(owner_window=0x1234))


@given(
    prefix=st.text(max_size=10),
    typed=st.lists(st.sampled_from(["q", "w", "a", "s", "`"]), min_size=1, max_size=12).map(
        "".join
    ),
    suffix=st.text(max_size=10),
)
def test_converting_and_undoing_restores_exact_original_text(
    prefix: str, typed: str, suffix: str
) -> None:
    original = f"{prefix}{typed}{suffix}"
    service, _clipboard, injector, *_ = _build_harness(
        selection=original,
        layouts=FakeLayoutProvider(installed=("00000409", "00000401"), active="00000409"),
    )
    if service.trigger():
        assert injector.selection != original
        assert service.trigger()
        assert injector.selection == original


def test_copy_waits_until_the_hotkey_keys_are_released(
    caplog: pytest.LogCaptureFixture,
) -> None:
    keys = FakeKeyState(held_polls=3)
    service, _clipboard, injector, *_ = _build_harness(
        selection="qwas", extras=HarnessExtras(key_state=keys)
    )
    caplog.set_level(logging.DEBUG, logger="sahh.core.layout_fix")

    assert service.trigger(DEFAULT_LAYOUT_SWAP_HOTKEY)

    timeline = _without_focus(injector.events)
    assert timeline[:5] == ["held", "held", "held", "released", "copy"]
    assert keys.queried == [DEFAULT_LAYOUT_SWAP_HOTKEY] * 4
    assert "still down" not in caplog.text


def test_copy_is_sent_after_the_release_timeout_when_keys_stay_down(
    caplog: pytest.LogCaptureFixture,
) -> None:
    keys = FakeKeyState(held_polls=None)
    service, _clipboard, injector, *_ = _build_harness(
        selection="qwas", extras=HarnessExtras(key_state=keys)
    )
    caplog.set_level(logging.DEBUG, logger="sahh.core.layout_fix")

    assert service.trigger(DEFAULT_LAYOUT_SWAP_HOTKEY)

    timeline = _without_focus(injector.events)
    polls = timeline[: timeline.index("copy")]
    assert set(polls) == {"held"}
    expected_polls = round(KEY_RELEASE_TIMEOUT_SECONDS / KEY_RELEASE_POLL_SECONDS) + 1
    assert len(polls) == expected_polls
    assert "copy sent while keys were still down: Ctrl, Backquote" in caplog.text


def test_trigger_without_a_hotkey_does_not_wait_for_keys() -> None:
    keys = FakeKeyState(held_polls=None)
    service, _clipboard, injector, *_ = _build_harness(
        selection="qwas", extras=HarnessExtras(key_state=keys)
    )

    assert service.trigger()

    assert keys.queried == []
    assert _without_focus(injector.events)[0] == "copy"


def _without_focus(events: list[str]) -> list[str]:
    return [event for event in events if not event.startswith("capture:")]


def test_pasted_conversion_is_selected_again_so_the_next_press_reverts_it() -> None:
    service, clipboard, injector, *_ = _build_harness(selection="qwas", previous_clipboard="keep")

    assert service.trigger()
    assert injector.selection == "ضصشس"
    assert clipboard.read_text() == "keep"
    timeline = _without_focus(injector.events)
    assert timeline[timeline.index("paste") :] == ["paste", "extend:left:4", "copy"]

    assert service.trigger()
    assert injector.selection == "qwas"
    assert clipboard.read_text() == "keep"


def test_selection_keys_that_move_forward_are_undone_and_the_other_direction_used() -> None:
    service, _clipboard, injector, *_ = _build_harness(selection="qwas")
    injector.rtl_paragraph = True
    injector.document += " tail"

    assert service.trigger()

    assert injector.selection == "ضصشس"
    assert injector.document == "ضصشس tail"
    timeline = _without_focus(injector.events)
    assert timeline[timeline.index("paste") :] == [
        "paste",
        "extend:left:4",
        "copy",
        "extend:right:4",
        "extend:right:4",
        "copy",
    ]
    assert service.trigger()
    assert injector.document == "qwas tail"


def test_a_forward_move_at_the_end_of_the_text_selects_nothing_and_is_not_undone() -> None:
    service, _clipboard, injector, *_ = _build_harness(selection="qwas")
    injector.rtl_paragraph = True

    assert service.trigger()

    assert injector.selection == "ضصشس"
    timeline = _without_focus(injector.events)
    assert timeline[timeline.index("paste") :] == [
        "paste",
        "extend:left:4",
        "copy",
        "extend:right:4",
        "copy",
    ]


def test_line_breaks_count_as_one_caret_step_when_selecting_again() -> None:
    service, _clipboard, injector, *_ = _build_harness(selection="qw\r\nas")

    assert service.trigger()

    assert injector.selection == "ضص\r\nشس"
    assert "extend:left:5" in injector.events


def test_text_that_cannot_be_selected_again_is_left_with_the_caret_after_it(
    caplog: pytest.LogCaptureFixture,
) -> None:
    service, _clipboard, injector, *_ = _build_harness(selection="qwas")
    injector.ignores_selection_keys = True
    caplog.set_level(logging.INFO, logger="sahh.core.layout_fix")

    assert service.trigger()

    assert injector.document == "ضصشس"
    assert injector.selection == ""
    assert "could not select the pasted text again" in caplog.text
    assert not service.trigger()
    assert "no text selected" in caplog.text


def test_text_longer_than_the_selection_limit_is_not_selected_again() -> None:
    long_text = "q" * (MAX_RESELECT_STEPS + 1)
    service, _clipboard, injector, *_ = _build_harness(selection=long_text)

    assert service.trigger()

    assert injector.selection == ""
    assert not any(event.startswith("extend:") for event in injector.events)


def test_conversion_switches_the_window_to_the_target_layout_and_revert_back() -> None:
    layouts = FakeLayoutProvider(active="00000409")
    service, _clipboard, injector, *_ = _build_harness(selection="qwas", layouts=layouts)

    assert service.trigger()
    assert layouts.activated == ["00000401"]

    assert service.trigger()
    assert injector.selection == "qwas"
    assert layouts.activated == ["00000401", "00000409"]


def test_the_layout_is_not_switched_when_the_setting_is_off() -> None:
    layouts = FakeLayoutProvider()
    extras = HarnessExtras(
        settings=FakeSettingsStore(AppSettings(switch_layout_after_conversion=False))
    )
    service, *_ = _build_harness(selection="qwas", layouts=layouts, extras=extras)

    assert service.trigger()
    assert service.trigger()
    assert layouts.activated == []


def test_a_refused_layout_switch_is_logged_and_keeps_the_conversion(
    caplog: pytest.LogCaptureFixture,
) -> None:
    layouts = FakeLayoutProvider(accepts_switch=False)
    service, _clipboard, injector, *_ = _build_harness(selection="qwas", layouts=layouts)
    caplog.set_level(logging.INFO, logger="sahh.core.layout_fix")

    assert service.trigger()

    assert injector.selection == "\u0636\u0635\u0634\u0633"
    assert "could not switch the keyboard layout to alt-one" in caplog.text


def test_nothing_is_switched_when_no_text_is_replaced() -> None:
    layouts = FakeLayoutProvider()
    service, *_ = _build_harness(selection="", layouts=layouts)

    assert not service.trigger()
    assert layouts.activated == []


def test_a_revert_whose_text_has_no_source_layout_switches_nothing() -> None:
    layouts = FakeLayoutProvider()
    service, _clipboard, injector, *_, history = _build_harness(selection="ضص", layouts=layouts)
    history.record(FixRecord(fixer_id="layout_swap", original="...", fixed="ضص", confidence=1.0))

    assert service.trigger()

    assert injector.selection == "..."
    assert layouts.activated == []


def test_a_failure_while_selecting_again_still_restores_the_clipboard_and_switches() -> None:
    layouts = FakeLayoutProvider()
    service, clipboard, injector, *_ = _build_harness(
        selection="qwas", previous_clipboard="keep", layouts=layouts
    )

    def refuse(direction: CaretDirection, steps: int) -> None:
        raise InputInjectionError(requested=steps if direction else 0, inserted=0)

    injector.extend_selection = refuse  # type: ignore[method-assign]

    assert service.trigger()

    assert injector.document == "ضصشس"
    assert clipboard.read_text() == "keep"
    assert layouts.activated == ["00000401"]


def test_the_undo_never_presses_more_steps_than_the_extension() -> None:
    service, _clipboard, injector, *_ = _build_harness(selection="qwas")
    injector.rtl_paragraph = True
    injector.document += " a much longer tail"
    copies = 0
    original_copy = injector.copy

    def copy_a_whole_line() -> None:
        nonlocal copies
        copies += 1
        original_copy()
        if copies == 2:
            # Editors such as VS Code copy the whole line along with the selection's text.
            injector.clipboard.copy_from_another_application(injector.document)

    injector.copy = copy_a_whole_line  # type: ignore[method-assign]

    service.trigger()

    assert "extend:right:4" in injector.events
    assert not any(
        event.startswith("extend:right:") and event != "extend:right:4" for event in injector.events
    )


@pytest.mark.parametrize("code_point_caret", [False, True])
@pytest.mark.parametrize("rtl_paragraph", [False, True])
def test_pasted_arabic_with_harakat_reselects_in_grapheme_and_code_point_editors(
    code_point_caret: bool, rtl_paragraph: bool
) -> None:
    service, _clipboard, injector, *_ = _build_harness()
    injector.code_point_caret = code_point_caret
    injector.rtl_paragraph = rtl_paragraph
    injector.document = "pre qQwWas \u0636\u064e\u0635\u0650 post"
    injector.anchor = 4
    injector.active = 10

    assert service.trigger()
    assert injector.selection == "\u0636\u064e\u0635\u0650\u0634\u0633"
    assert (
        injector.document
        == "pre \u0636\u064e\u0635\u0650\u0634\u0633 \u0636\u064e\u0635\u0650 post"
    )

    assert service.trigger()
    assert injector.selection == "qQwWas"
    assert injector.document == "pre qQwWas \u0636\u064e\u0635\u0650 post"


def test_code_point_suffix_coincidence_in_trailing_text_is_undone_cleanly() -> None:
    # Trailing text starts with the 4-code-point tail of "\u0636\u064e\u0635\u0650\u0634\u0633"
    # ("\u0635\u0650\u0634\u0633", without leading space) followed by "zz", so in an RTL
    # code-point editor LEFT matches the tail first, extends to 6 code points, sees a mismatch,
    # undoes all 6 code-point steps, and RIGHT then selects the pasted text.
    service, _clipboard, injector, *_ = _build_harness()
    injector.code_point_caret = True
    injector.rtl_paragraph = True
    injector.document = "pre qQwWas\u0635\u0650\u0634\u0633zz"
    injector.anchor = 4
    injector.active = 10

    assert service.trigger()
    assert injector.selection == "\u0636\u064e\u0635\u0650\u0634\u0633"


@pytest.mark.parametrize("code_point_caret", [False, True])
def test_rtl_forward_clamping_into_marked_eof_tail_undoes_cleanly_in_both_editor_models(
    code_point_caret: bool,
) -> None:
    service, _clipboard, injector, *_ = _build_harness()
    injector.code_point_caret = code_point_caret
    injector.rtl_paragraph = True
    injector.document = "pre qwas\u0636\u064e\u0635"
    injector.anchor = 4
    injector.active = 8

    assert service.trigger()
    assert injector.selection == "\u0636\u0635\u0634\u0633"
    assert injector.document == "pre \u0636\u0635\u0634\u0633\u0636\u064e\u0635"


def test_reverting_a_tie_broken_conversion_switches_back_to_the_original_source_layout() -> None:
    layouts = FakeLayoutProvider(installed=("00000409", "00000401"), active="00000401")
    service, _clipboard, injector, *_ = _build_harness(selection="q\u0636", layouts=layouts)

    assert service.trigger()
    assert injector.selection == "qq"
    assert layouts.activated == ["00000409"]
    assert layouts.active == "00000409"

    assert service.trigger()
    assert injector.selection == "q\u0636"
    assert layouts.activated == ["00000409", "00000401"]
    assert layouts.active == "00000401"
