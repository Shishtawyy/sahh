import logging
from dataclasses import dataclass, field

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.clipboard_repair import (
    CLIPBOARD_CHANGED_MESSAGE,
    NO_TEXT_MESSAGE,
    NOTHING_TO_FIX_MESSAGE,
    UNDO_SKIPPED_MESSAGE,
    ClipboardRepairDependencies,
    ClipboardRepairService,
)
from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
from sahh.core.detection import Detection
from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.policy import ClipboardMode
from sahh.core.settings import AppSettings
from sahh.core.undo import UndoService
from sahh.errors import ClipboardHeldError, ClipboardUnavailableError
from tests.core.fakes import (
    FakeClipboard,
    FakeClipboardWatcher,
    FakeRepairPrompt,
    UppercaseFixer,
    text_entry,
)

# UppercaseFixer reports the share of lowercase letters as its confidence.
CERTAIN = "broken text"  # 1.0
LIKELY = "brokeN"  # 5 of 6 letters, about 0.83: Ask first offers, Auto-fix leaves it
DOUBTFUL = "bROKEN"  # 1 of 6 letters, about 0.17: below both thresholds


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


@dataclass
class FakeNotifier:
    messages: list[str] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        del title
        self.messages.append(message)


@dataclass(frozen=True)
class ConfidentNoOpFixer:
    """Detects a defect with certainty but changes nothing."""

    fixer_id: str = "noop"

    def detect(self, text: str) -> Detection:
        del text
        return Detection(1.0, "always")

    def fix(self, text: str) -> str:
        return text


class HeldClipboard(FakeClipboard):
    def read_text(self) -> str | None:
        raise ClipboardHeldError(owner_pid=4242)


class UnsnapshottableClipboard(FakeClipboard):
    def snapshot(self) -> ClipboardSnapshot:
        raise ClipboardHeldError(owner_pid=4242)


# Formats an application such as Word or Excel puts on the clipboard beside the text.
HTML = ClipboardEntry(49_400, "HTML Format", b"<b>broken text</b>")
CELLS = ClipboardEntry(49_500, "Biff12", b"\x00cells")


@dataclass
class Harness:
    service: ClipboardRepairService
    clipboard: FakeClipboard
    watcher: FakeClipboardWatcher
    prompt: FakeRepairPrompt
    history: FixHistory
    notifier: FakeNotifier
    settings: FakeSettingsStore

    def copy(self, text: str) -> None:
        """Copy ``text`` in another application and deliver the change notification."""
        self.clipboard.copy_from_another_application(text)
        self.watcher.emit()


def _harness(
    mode: ClipboardMode = ClipboardMode.ASK_FIRST,
    *,
    clipboard: FakeClipboard | None = None,
    fixer: UppercaseFixer | ConfidentNoOpFixer | None = None,
    ask_threshold: float = 0.6,
    auto_fix_threshold: float = 0.85,
) -> Harness:
    clipboard = clipboard if clipboard is not None else FakeClipboard()
    watcher = FakeClipboardWatcher()
    prompt = FakeRepairPrompt()
    history = FixHistory()
    notifier = FakeNotifier()
    settings = FakeSettingsStore(
        AppSettings(
            clipboard_mode=mode,
            clipboard_ask_threshold=ask_threshold,
            clipboard_auto_fix_threshold=auto_fix_threshold,
        )
    )
    service = ClipboardRepairService(
        ClipboardRepairDependencies(
            clipboard=clipboard,
            watcher=watcher,
            fixer=fixer if fixer is not None else UppercaseFixer(),
            history=history,
            undo_service=UndoService(history, clipboard),
            settings_store=settings,
            prompt=prompt,
            notifier=notifier,
        )
    )
    service.start()
    return Harness(service, clipboard, watcher, prompt, history, notifier, settings)


def test_start_and_stop_drive_the_watcher_and_close_the_prompt() -> None:
    harness = _harness()
    harness.copy(CERTAIN)
    assert harness.prompt.current is not None

    harness.service.stop()

    assert harness.watcher.on_change is None
    assert harness.watcher.stopped == 1
    assert harness.prompt.current is None


def test_off_never_reads_the_clipboard() -> None:
    harness = _harness(ClipboardMode.OFF, clipboard=HeldClipboard())
    harness.watcher.emit()
    assert harness.prompt.shown == []


def test_ask_first_offers_a_fix_and_leaves_the_clipboard_unchanged() -> None:
    harness = _harness()

    harness.copy(LIKELY)

    assert harness.clipboard.read_text() == LIKELY
    assert not harness.clipboard.holds_own_text()
    assert harness.prompt.current is not None
    assert harness.prompt.current.kind == "fix"
    notice = harness.prompt.current.notice
    assert notice.fixer_id == "upper"
    assert notice.confidence == pytest.approx(5 / 6)
    assert notice.length == len(LIKELY)
    assert len(harness.history) == 0


def test_accepting_the_offer_fixes_the_clipboard_records_it_and_offers_undo() -> None:
    harness = _harness()
    harness.copy(LIKELY)

    harness.prompt.click()

    assert harness.clipboard.read_text() == "BROKEN"
    assert harness.clipboard.holds_own_text()
    (record,) = harness.history.entries()
    assert (record.fixer_id, record.original, record.fixed) == ("upper", LIKELY, "BROKEN")
    assert record.target is FixTarget.CLIPBOARD
    assert record.confidence == pytest.approx(5 / 6)
    assert harness.prompt.current is not None
    assert harness.prompt.current.kind == "undo"


def test_the_own_write_of_a_fix_is_not_inspected_again() -> None:
    harness = _harness()
    harness.copy(LIKELY)
    harness.prompt.click()
    undo_prompt = harness.prompt.current

    harness.watcher.emit()

    assert harness.prompt.current is undo_prompt
    assert len(harness.prompt.shown) == 2
    assert len(harness.history) == 1


def test_a_clipboard_change_withdraws_the_offer_without_side_effects() -> None:
    harness = _harness()
    harness.copy(LIKELY)
    offer = harness.prompt.current
    assert offer is not None

    harness.copy("NOTHING TO FIX")

    assert harness.prompt.current is None
    offer.action()
    assert harness.clipboard.read_text() == "NOTHING TO FIX"
    assert len(harness.history) == 0


def test_accepting_after_an_unreported_change_fixes_nothing() -> None:
    harness = _harness()
    harness.copy(LIKELY)
    # The change notification is still queued when the user presses Fix.
    harness.clipboard.copy_from_another_application("other text")

    harness.prompt.click()

    assert harness.clipboard.read_text() == "other text"
    assert len(harness.history) == 0
    assert harness.notifier.messages == [CLIPBOARD_CHANGED_MESSAGE]


def test_auto_fix_repairs_at_once_and_offers_undo() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)

    harness.copy(CERTAIN)

    assert harness.clipboard.read_text() == CERTAIN.upper()
    assert harness.clipboard.holds_own_text()
    assert harness.prompt.current is not None
    assert harness.prompt.current.kind == "undo"
    assert harness.history.latest() == FixRecord(
        "upper", CERTAIN, CERTAIN.upper(), 1.0, FixTarget.CLIPBOARD
    )


def test_undo_puts_the_original_back_without_triggering_detection() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    harness.copy(CERTAIN)

    harness.prompt.click()
    harness.watcher.emit()

    assert harness.clipboard.read_text() == CERTAIN
    assert harness.prompt.current is None
    assert len(harness.prompt.shown) == 1


def test_undo_after_the_user_copied_something_else_changes_nothing() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    harness.copy(CERTAIN)
    undo = harness.prompt.current
    assert undo is not None
    harness.clipboard.copy_from_another_application("NEW")

    undo.action()

    assert harness.clipboard.read_text() == "NEW"
    assert harness.notifier.messages == [UNDO_SKIPPED_MESSAGE]


def test_auto_fix_leaves_text_below_its_threshold_alone_and_does_not_ask() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    harness.copy(LIKELY)
    assert harness.clipboard.read_text() == LIKELY
    assert harness.prompt.shown == []


def test_text_below_the_ask_threshold_is_left_alone() -> None:
    harness = _harness()
    harness.copy(DOUBTFUL)
    assert harness.prompt.shown == []


def test_the_thresholds_are_read_from_the_settings_at_each_change() -> None:
    harness = _harness()
    harness.settings.settings = AppSettings(clipboard_ask_threshold=0.9)
    harness.copy(LIKELY)
    assert harness.prompt.shown == []
    harness.settings.settings = AppSettings(clipboard_mode=ClipboardMode.AUTO_FIX)
    harness.copy(CERTAIN)
    assert harness.clipboard.read_text() == CERTAIN.upper()


def test_a_fix_that_changes_nothing_is_neither_offered_nor_applied() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX, fixer=ConfidentNoOpFixer())
    harness.copy("text")
    assert harness.prompt.shown == []
    assert not harness.clipboard.holds_own_text()
    assert len(harness.history) == 0


def test_one_change_reported_twice_is_handled_once() -> None:
    harness = _harness()
    harness.copy(LIKELY)
    harness.watcher.emit()
    assert len(harness.prompt.shown) == 1


def test_a_clipboard_without_text_is_left_alone() -> None:
    harness = _harness()
    harness.clipboard.clear()
    harness.watcher.emit()
    assert harness.prompt.shown == []


def test_an_unreadable_clipboard_is_logged_and_skipped(
    caplog: pytest.LogCaptureFixture,
) -> None:
    harness = _harness(clipboard=HeldClipboard())
    with caplog.at_level(logging.WARNING):
        harness.watcher.emit()
    assert harness.prompt.shown == []
    assert "held by another application" in caplog.text


def test_a_failed_write_is_reported_and_not_recorded() -> None:
    class ReadOnlyClipboard(FakeClipboard):
        def write_text(self, text: str) -> None:
            del text
            message = "the clipboard rejected the text"
            raise ClipboardUnavailableError(message)

    harness = _harness(ClipboardMode.AUTO_FIX, clipboard=ReadOnlyClipboard())
    harness.copy(CERTAIN)
    assert len(harness.history) == 0
    assert harness.prompt.shown == []
    assert harness.notifier.messages == ["the clipboard rejected the text"]


@pytest.mark.parametrize("mode", list(ClipboardMode))
def test_the_manual_fix_works_in_every_mode(mode: ClipboardMode) -> None:
    harness = _harness(mode)
    harness.clipboard.copy_from_another_application(LIKELY)

    assert harness.service.fix_clipboard()

    assert harness.clipboard.read_text() == "BROKEN"
    assert harness.prompt.current is not None
    assert harness.prompt.current.kind == "undo"


def test_the_manual_fix_replaces_a_pending_offer() -> None:
    harness = _harness()
    harness.copy(LIKELY)
    offer = harness.prompt.current

    assert harness.service.fix_clipboard()

    assert harness.prompt.current is not offer
    assert len(harness.history) == 1


def test_the_manual_fix_pressed_again_on_its_output_restores_the_original() -> None:
    harness = _harness(ClipboardMode.OFF)
    harness.clipboard.copy_from_another_application(CERTAIN)
    assert harness.service.fix_clipboard()

    assert harness.service.fix_clipboard()

    assert harness.clipboard.read_text() == CERTAIN
    assert harness.prompt.current is None
    assert len(harness.history) == 1


def test_the_manual_fix_does_not_revert_the_same_text_copied_from_elsewhere() -> None:
    harness = _harness(ClipboardMode.OFF)
    harness.clipboard.copy_from_another_application(CERTAIN)
    assert harness.service.fix_clipboard()
    harness.clipboard.copy_from_another_application(CERTAIN.upper())

    assert not harness.service.fix_clipboard()

    assert harness.clipboard.read_text() == CERTAIN.upper()
    assert harness.notifier.messages == [NOTHING_TO_FIX_MESSAGE]


def test_the_manual_fix_reports_an_empty_clipboard() -> None:
    harness = _harness()
    assert not harness.service.fix_clipboard()
    assert harness.notifier.messages == [NO_TEXT_MESSAGE]


def test_the_manual_fix_keeps_the_ask_threshold() -> None:
    harness = _harness(ClipboardMode.OFF)
    harness.clipboard.copy_from_another_application(DOUBTFUL)
    assert not harness.service.fix_clipboard()
    assert harness.clipboard.read_text() == DOUBTFUL
    assert harness.notifier.messages == [NOTHING_TO_FIX_MESSAGE]


def test_the_manual_fix_reports_an_unreadable_clipboard() -> None:
    harness = _harness(clipboard=HeldClipboard())
    assert not harness.service.fix_clipboard()
    (message,) = harness.notifier.messages
    assert "held by another application" in message


def test_no_clipboard_content_reaches_the_log(caplog: pytest.LogCaptureFixture) -> None:
    private = "secret password text"
    harness = _harness(ClipboardMode.AUTO_FIX)
    with caplog.at_level(logging.DEBUG):
        harness.copy(private)
        harness.prompt.click()
        harness.settings.settings = AppSettings()
        harness.copy("another secret")
        harness.prompt.click()
        harness.service.fix_clipboard()
    assert caplog.records
    assert "secret" not in caplog.text.lower()


@given(
    text=st.text(),
    mode=st.sampled_from([ClipboardMode.OFF, ClipboardMode.ASK_FIRST]),
    threshold=st.floats(min_value=0.0, max_value=1.0),
)
def test_without_auto_fix_a_change_never_writes_the_clipboard(
    text: str, mode: ClipboardMode, threshold: float
) -> None:
    harness = _harness(mode, ask_threshold=threshold)
    harness.copy(text)
    assert harness.clipboard.read_text() == text
    assert not harness.clipboard.holds_own_text()


@given(text=st.text(), threshold=st.floats(min_value=0.0, max_value=1.0))
def test_auto_fix_followed_by_undo_gives_the_copied_text_back(text: str, threshold: float) -> None:
    harness = _harness(ClipboardMode.AUTO_FIX, auto_fix_threshold=threshold)
    harness.copy(text)
    if harness.prompt.current is not None:
        harness.prompt.click()
    assert harness.clipboard.read_text() == text


def test_undo_puts_back_every_format_copied_with_the_text() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    harness.clipboard.copy_formats_from_another_application(text_entry(CERTAIN), HTML, CELLS)
    copied = harness.clipboard.snapshot()
    harness.watcher.emit()
    assert harness.clipboard.read_text() == CERTAIN.upper()

    harness.prompt.click()
    harness.watcher.emit()

    assert harness.clipboard.snapshot() == copied
    assert harness.prompt.current is None


def test_the_manual_fix_pressed_again_puts_back_every_format_copied_with_the_text() -> None:
    harness = _harness(ClipboardMode.OFF)
    harness.clipboard.copy_formats_from_another_application(text_entry(CERTAIN), HTML)
    copied = harness.clipboard.snapshot()
    assert harness.service.fix_clipboard()

    assert harness.service.fix_clipboard()

    assert harness.clipboard.snapshot() == copied


def test_undo_does_not_restore_formats_over_the_same_text_copied_elsewhere() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    harness.clipboard.copy_formats_from_another_application(text_entry(CERTAIN), HTML)
    harness.watcher.emit()
    undo = harness.prompt.current
    assert undo is not None
    harness.clipboard.copy_formats_from_another_application(text_entry(CERTAIN.upper()), CELLS)

    undo.action()

    assert harness.clipboard.snapshot() == ClipboardSnapshot((text_entry(CERTAIN.upper()), CELLS))
    assert harness.notifier.messages == [UNDO_SKIPPED_MESSAGE]


def test_a_clipboard_that_cannot_be_saved_is_left_unfixed() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX, clipboard=UnsnapshottableClipboard())

    harness.copy(CERTAIN)

    assert harness.clipboard.read_text() == CERTAIN
    assert len(harness.history) == 0
    assert harness.prompt.current is None
    assert len(harness.notifier.messages) == 1
    assert "4242" in harness.notifier.messages[0]


def test_changes_while_suspended_are_never_handled() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)

    with harness.service.suspended():
        harness.copy(CERTAIN)
    # The notification queued during the suspension arrives after it.
    harness.watcher.emit()

    assert harness.clipboard.read_text() == CERTAIN
    assert harness.prompt.shown == []
    assert len(harness.history) == 0


def test_a_change_after_a_suspension_is_handled() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)
    with harness.service.suspended():
        harness.copy(DOUBTFUL)

    harness.copy(CERTAIN)

    assert harness.clipboard.read_text() == CERTAIN.upper()


def test_the_manual_fix_does_nothing_while_suspended() -> None:
    harness = _harness(ClipboardMode.OFF)
    harness.clipboard.copy_from_another_application(CERTAIN)

    with harness.service.suspended():
        changed = harness.service.fix_clipboard()

    assert not changed
    assert harness.clipboard.read_text() == CERTAIN
    assert harness.notifier.messages == []


def test_prompt_buttons_do_nothing_while_suspended() -> None:
    harness = _harness()
    harness.copy(CERTAIN)
    with harness.service.suspended():
        harness.prompt.click()
    assert harness.clipboard.read_text() == CERTAIN

    harness.settings.settings = AppSettings(clipboard_mode=ClipboardMode.AUTO_FIX)
    harness.copy(CERTAIN)
    with harness.service.suspended():
        harness.prompt.click()
    assert harness.clipboard.read_text() == CERTAIN.upper()


def test_a_suspension_ends_when_its_block_raises() -> None:
    harness = _harness(ClipboardMode.AUTO_FIX)

    with pytest.raises(ClipboardHeldError), harness.service.suspended():
        raise ClipboardHeldError(owner_pid=4242)
    harness.copy(CERTAIN)

    assert harness.clipboard.read_text() == CERTAIN.upper()
