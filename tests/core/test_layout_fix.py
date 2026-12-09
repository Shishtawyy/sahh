import logging
from collections.abc import Sequence
from dataclasses import dataclass, field

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.history import FixHistory
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.layout_fix import (
    LayoutFixDependencies,
    LayoutFixService,
    LayoutFixTiming,
    detect_source_layout,
)
from sahh.core.undo import UndoService
from sahh.errors import InputInjectionError
from sahh.fixers.layout_swap import LayoutConversion
from tests.core.fakes import FakeClipboard

LATIN_LAYOUT = KeyboardLayout(
    "lat",
    {"en": "Latin"},
    {
        KeyStroke("E00", 1): "`",
        KeyStroke("E01", 1): "1",
        KeyStroke("D01", 1): "q",
        KeyStroke("D02", 1): "w",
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
        KeyStroke("D02", 1): "\u0635",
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
class FakeEditorInputInjector:
    """Simulates a focused editor with a current selection against ``FakeClipboard``."""

    clipboard: FakeClipboard
    selection: str = ""
    fail_copy: bool = False
    fail_paste: bool = False
    events: list[str] = field(default_factory=list)

    def copy(self) -> None:
        self.events.append("copy")
        if self.fail_copy:
            raise InputInjectionError(requested=4, inserted=0)
        if self.selection:
            self.clipboard.copy_from_another_application(self.selection)

    def paste(self) -> None:
        self.events.append("paste")
        if self.fail_paste:
            raise InputInjectionError(requested=4, inserted=0)
        pasted = self.clipboard.read_text()
        if pasted is not None:
            self.selection = pasted


@dataclass
class FakeLayoutProvider:
    installed: tuple[str, ...] = ("00000409", "00000401")
    active: str | None = "00000409"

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
class FakeNotifier:
    messages: list[tuple[str, str]] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        self.messages.append((title, message))


def _build_harness(
    *,
    selection: str = "",
    previous_clipboard: str | None = "saved clipboard",
    installed: tuple[str, ...] = ("00000409", "00000401"),
    active: str | None = "00000409",
    choices: list[str | None] | None = None,
) -> tuple[
    LayoutFixService,
    FakeClipboard,
    FakeEditorInputInjector,
    FakeFocusTracker,
    FakeTargetPicker,
    FakeNotifier,
    FixHistory,
]:
    clipboard = FakeClipboard()
    if previous_clipboard is not None:
        clipboard.copy_from_another_application(previous_clipboard)
    shared_timeline: list[str] = []
    injector = FakeEditorInputInjector(
        clipboard=clipboard, selection=selection, events=shared_timeline
    )
    focus = FakeFocusTracker(events=shared_timeline)
    picker = FakeTargetPicker(choices=list(choices or []), events=shared_timeline)
    notifier = FakeNotifier()
    history = FixHistory()
    undo = UndoService(history, clipboard)
    deps = LayoutFixDependencies(
        pack_layouts=(LATIN_LAYOUT, FIRST_ALT_LAYOUT, SECOND_ALT_LAYOUT),
        layout_provider=FakeLayoutProvider(installed=installed, active=active),
        clipboard=clipboard,
        input_injector=injector,
        focus_tracker=focus,
        target_picker=picker,
        notifier=notifier,
        history=history,
        undo_service=undo,
        converter=_convert,
        timing=LayoutFixTiming(
            copy_poll_attempts=2,
            copy_poll_seconds=0.0,
            paste_settle_seconds=0.0,
            focus_settle_seconds=0.0,
        ),
        sleep=lambda _seconds: None,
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
        installed=("00000409", "00000401", "00000408"),
        choices=["alt-two", "alt-one"],
    )

    assert service.trigger()
    assert injector.selection == "\u03b1\u03b2"
    assert picker.seen_candidates[0] == ["alt-one", "alt-two"]
    # Copy runs before showing the popup, focus is restored after picking and before pasting.
    assert focus.events == ["capture:101", "copy", "pick:alt-one,alt-two", "restore:101", "paste"]
    assert clipboard.read_text() == "saved clipboard"

    # Second conversion starts with the most recently chosen target ("alt-two") first.
    injector.selection = "as"
    assert service.trigger()
    assert picker.seen_candidates[1] == ["alt-two", "alt-one"]
    assert injector.selection == "\u0634\u0633"


def test_cancelling_three_layout_popup_restores_clipboard_and_focus_without_pasting() -> None:
    service, clipboard, injector, focus, _picker, _notifier, history = _build_harness(
        selection="qw",
        installed=("00000409", "00000401", "00000408"),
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
        installed=("00000409", "00000401"),
        active="00000401",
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
        installed=("00000409", "0000040c"),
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
        active=None,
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
        installed=("00000409", "00000401"),
        active="00000409",
    )
    if service.trigger():
        assert injector.selection != original
        assert service.trigger()
        assert injector.selection == original
