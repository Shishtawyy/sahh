import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.history import (
    DEFAULT_HISTORY_CAPACITY,
    FixHistory,
    FixRecord,
    FixTarget,
    RecordedFix,
)
from sahh.core.undo import UndoService
from sahh.errors import ClipboardUnavailableError
from sahh.ui.presenters.history import (
    COPY_FIXED_TEXT,
    COPY_ORIGINAL_TEXT,
    EMPTY_HISTORY_TEXT,
    MAX_PREVIEW_LENGTH,
    RECENT_FIXES_TEXT,
    RESTORE_ORIGINAL_TEXT,
    HistoryMenuPresenter,
    HistoryMenuViewModel,
    format_fixer_label,
    format_history_entry_label,
    format_output_preview,
)
from tests.core.fakes import FakeClipboard


@dataclass
class FakeHistoryMenuView:
    rendered: list[HistoryMenuViewModel] = field(default_factory=list)

    def render_history(self, model: HistoryMenuViewModel) -> None:
        self.rendered.append(model)

    @property
    def latest(self) -> HistoryMenuViewModel:
        return self.rendered[-1]


@dataclass
class FakeNotifier:
    messages: list[tuple[str, str]] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        self.messages.append((title, message))


class BrokenClipboard(FakeClipboard):
    def read_text(self) -> str | None:
        message = "clipboard inaccessible"
        raise ClipboardUnavailableError(message)

    def write_text(self, text: str) -> None:
        del text
        message = "clipboard inaccessible"
        raise ClipboardUnavailableError(message)


@pytest.mark.parametrize(
    ("fixer_id", "expected"),
    [
        ("layout_swap", "Wrong-layout fix"),
        ("baked_repair", "Baked-text repair"),
        ("preshape", "Pre-shaping"),
        ("digit_convert", "Digit convert"),
        ("", "Fix"),
    ],
)
def test_formats_known_and_custom_fixer_labels(fixer_id: str, expected: str) -> None:
    assert format_fixer_label(fixer_id) == expected


def test_formats_single_line_output_preview_with_line_breaks_as_spaces_and_ellipsis() -> None:
    multiline = "first line\r\nsecond line\nthird\rline\twith\u2028breaks\u2029end\n"
    assert format_output_preview(multiline, max_length=60) == (
        "first line second line third line with breaks end"
    )

    long_arabic = "ذهب الطلاب إلى المكتبة العامة لاستعارة الكتب والمراجع العلمية"
    default_truncated = format_output_preview(long_arabic)
    assert len(default_truncated) == MAX_PREVIEW_LENGTH
    assert default_truncated.endswith("\u2026")
    truncated = format_output_preview(long_arabic, max_length=20)
    assert len(truncated) == 20
    assert truncated.endswith("\u2026")
    assert "\n" not in truncated

    assert format_output_preview("   \r\n\t  ") == ""


@given(text=st.text(), max_length=st.integers(min_value=4, max_value=64))
def test_output_preview_is_always_single_line_and_bounded(text: str, max_length: int) -> None:
    preview = format_output_preview(text, max_length=max_length)
    assert len(preview) <= max_length
    assert all(
        ch not in preview for ch in ("\r", "\n", "\t", "\v", "\f", "\x85", "\u2028", "\u2029")
    )


def test_entry_label_combines_fixer_time_and_preview() -> None:
    timestamp = datetime(2026, 12, 16, 9, 7, tzinfo=UTC)
    entry = RecordedFix(
        fix=FixRecord("layout_swap", "hgsghl ugd;l", "السلام عليكم", 1.0, FixTarget.IN_PLACE),
        recorded_at=timestamp,
    )
    assert format_history_entry_label(entry) == "Wrong-layout fix (09:07): السلام عليكم"

    blank_entry = RecordedFix(
        fix=FixRecord("baked_repair", "old", "\n\n", 0.9, FixTarget.CLIPBOARD),
        recorded_at=timestamp,
    )
    assert format_history_entry_label(blank_entry) == "Baked-text repair (09:07)"


def test_empty_history_renders_disabled_placeholder_item() -> None:
    view = FakeHistoryMenuView()
    history = FixHistory()
    clipboard = FakeClipboard()
    presenter = HistoryMenuPresenter(view, history, UndoService(history, clipboard))

    presenter.refresh()

    assert view.latest.title == RECENT_FIXES_TEXT
    assert view.latest.entries == ()
    assert view.latest.empty_text == EMPTY_HISTORY_TEXT


def test_lists_last_twenty_fixes_newest_first_with_actions() -> None:
    base = datetime(2026, 12, 16, 14, 0, tzinfo=UTC)
    counter = 0

    def next_time() -> datetime:
        nonlocal counter
        value = base + timedelta(minutes=counter)
        counter += 1
        return value

    history = FixHistory(clock=next_time)
    for number in range(25):
        history.record(
            FixRecord("layout_swap", f"orig {number}", f"fixed {number}", 1.0, FixTarget.IN_PLACE)
        )

    view = FakeHistoryMenuView()
    clipboard = FakeClipboard()
    presenter = HistoryMenuPresenter(view, history, UndoService(history, clipboard))
    presenter.refresh()

    entries = view.latest.entries
    assert len(entries) == DEFAULT_HISTORY_CAPACITY
    assert entries[0].label == "Wrong-layout fix (14:24): fixed 24"
    assert entries[-1].label == "Wrong-layout fix (14:05): fixed 5"
    assert entries[0].restore_text == RESTORE_ORIGINAL_TEXT
    assert entries[0].copy_original_text == COPY_ORIGINAL_TEXT
    assert entries[0].copy_fixed_text == COPY_FIXED_TEXT
    assert entries[0].actions_enabled


def test_actions_operate_on_refreshed_snapshot_through_undo_service_without_logging_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    stamp = datetime(2026, 12, 16, 15, 30, tzinfo=UTC)
    history = FixHistory(clock=lambda: stamp)
    first = FixRecord("baked_repair", "secret-orig-1", "secret-fixed-1", 0.95, FixTarget.CLIPBOARD)
    second = FixRecord("layout_swap", "secret-orig-2", "secret-fixed-2", 1.0, FixTarget.IN_PLACE)
    history.record(first)
    history.record(second)

    clipboard = FakeClipboard()
    notifier = FakeNotifier()
    view = FakeHistoryMenuView()
    presenter = HistoryMenuPresenter(
        view, history, UndoService(history, clipboard), notifier=notifier
    )
    presenter.refresh()

    # Recording another fix before refresh must not shift indices of the open menu snapshot.
    history.record(
        FixRecord("preshape", "secret-orig-3", "secret-fixed-3", 1.0, FixTarget.CLIPBOARD)
    )

    with caplog.at_level(logging.INFO):
        assert presenter.copy_fixed(1)
        assert clipboard.read_text() == "secret-fixed-1"
        assert presenter.restore_original(1)
        assert clipboard.read_text() == "secret-orig-1"
        assert notifier.messages == []

        # Clipboard holds secret-orig-1 rather than secret-fixed-1, so restoring again
        # leaves clipboard untouched and notifies the user.
        assert not presenter.restore_original(1)
        assert clipboard.read_text() == "secret-orig-1"
        assert len(notifier.messages) == 1

        assert presenter.copy_original(0)
        assert clipboard.read_text() == "secret-orig-2"

    assert "secret-" not in caplog.text


def test_handles_out_of_range_missing_undo_and_clipboard_errors_safely() -> None:
    stamp = datetime(2026, 12, 16, 16, 0, tzinfo=UTC)
    history = FixHistory(clock=lambda: stamp)
    history.record(FixRecord("baked_repair", "orig", "fixed", 0.9, FixTarget.CLIPBOARD))

    no_undo_view = FakeHistoryMenuView()
    no_undo_presenter = HistoryMenuPresenter(no_undo_view, history, undo_service=None)
    no_undo_presenter.refresh()
    assert not no_undo_view.latest.entries[0].actions_enabled
    assert not no_undo_presenter.restore_original(0)
    assert not no_undo_presenter.copy_original(0)
    assert not no_undo_presenter.copy_fixed(0)

    notifier = FakeNotifier()
    broken_presenter = HistoryMenuPresenter(
        FakeHistoryMenuView(),
        history,
        UndoService(history, BrokenClipboard()),
        notifier=notifier,
    )
    broken_presenter.refresh()
    assert not broken_presenter.restore_original(99)
    assert not broken_presenter.restore_original(0)
    assert not broken_presenter.copy_original(0)
    assert not broken_presenter.copy_fixed(0)
    assert len(notifier.messages) == 3


def test_restore_is_offered_only_for_fixes_applied_to_the_clipboard() -> None:
    history = FixHistory()
    history.record(FixRecord("baked_repair", "old", "new", 0.9, FixTarget.CLIPBOARD))
    history.record(FixRecord("layout_swap", "qwas", "ضصشس", 1.0, FixTarget.IN_PLACE))
    view = FakeHistoryMenuView()
    presenter = HistoryMenuPresenter(view, history, UndoService(history, FakeClipboard()))

    presenter.refresh()

    pasted, copied = view.latest.entries
    assert not pasted.restore_available
    assert copied.restore_available
    assert pasted.actions_enabled


def test_restore_of_a_fix_pasted_in_place_does_nothing_and_says_nothing() -> None:
    history = FixHistory()
    history.record(FixRecord("layout_swap", "qwas", "ضصشس", 1.0, FixTarget.IN_PLACE))
    clipboard = FakeClipboard()
    clipboard.copy_from_another_application("ضصشس")
    notifier = FakeNotifier()
    presenter = HistoryMenuPresenter(
        FakeHistoryMenuView(), history, UndoService(history, clipboard), notifier=notifier
    )
    presenter.refresh()

    assert not presenter.restore_original(0)
    assert clipboard.read_text() == "ضصشس"
    assert notifier.messages == []
