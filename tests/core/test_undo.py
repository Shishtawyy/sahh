import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.ports import ClipboardBackend
from sahh.core.undo import UndoService
from tests.core.fakes import FakeClipboard

FIX = FixRecord("upper", "abc", "ABC", 0.9, FixTarget.CLIPBOARD)


@pytest.fixture
def clipboard() -> FakeClipboard:
    return FakeClipboard()


@pytest.fixture
def history() -> FixHistory:
    history = FixHistory()
    history.record(FIX)
    return history


def test_fake_clipboard_satisfies_the_port(clipboard: FakeClipboard) -> None:
    assert isinstance(clipboard, ClipboardBackend)


def test_undo_restores_the_original_while_the_fix_is_on_the_clipboard(
    history: FixHistory, clipboard: FakeClipboard
) -> None:
    clipboard.write_text("ABC")
    assert UndoService(history, clipboard).undo_last()
    assert clipboard.read_text() == "abc"
    assert clipboard.holds_own_text()


def test_undo_leaves_newer_clipboard_content_alone(
    history: FixHistory, clipboard: FakeClipboard
) -> None:
    clipboard.copy_from_another_application("something else")
    assert not UndoService(history, clipboard).undo_last()
    assert clipboard.read_text() == "something else"


def test_undo_without_history_does_nothing(clipboard: FakeClipboard) -> None:
    clipboard.write_text("ABC")
    assert not UndoService(FixHistory(), clipboard).undo_last()
    assert clipboard.read_text() == "ABC"


def test_restores_an_older_entry_only_while_its_fix_is_on_the_clipboard(
    history: FixHistory, clipboard: FakeClipboard
) -> None:
    newer = FixRecord("upper", "def", "DEF", 0.9, FixTarget.CLIPBOARD)
    history.record(newer)
    service = UndoService(history, clipboard)
    clipboard.write_text("DEF")
    assert not service.restore_original(FIX)
    clipboard.write_text("ABC")
    assert service.restore_original(FIX)
    assert clipboard.read_text() == "abc"


def test_copies_either_side_of_a_fix(history: FixHistory, clipboard: FakeClipboard) -> None:
    service = UndoService(history, clipboard)
    service.copy_original(FIX)
    assert clipboard.read_text() == "abc"
    service.copy_fixed(FIX)
    assert clipboard.read_text() == "ABC"
    assert clipboard.holds_own_text()


def test_reverts_text_that_a_recorded_fix_produced(history: FixHistory) -> None:
    service = UndoService(history, FakeClipboard())
    assert service.revert("ABC", "upper") == "abc"
    assert service.revert("unrelated", "upper") is None


def test_reverts_only_fixes_of_the_given_fixer(history: FixHistory) -> None:
    history.record(FixRecord("lower", "ABC", "abc", 0.9, FixTarget.CLIPBOARD))
    service = UndoService(history, FakeClipboard())
    assert service.revert("ABC", "lower") is None
    assert service.revert("abc", "lower") == "ABC"
    assert service.revert("ABC", "upper") == "abc"


@given(original=st.text(), fixed=st.text())
def test_undo_restores_any_original(original: str, fixed: str) -> None:
    assume(original != fixed)
    history = FixHistory()
    history.record(FixRecord("any", original, fixed, 1.0, FixTarget.CLIPBOARD))
    clipboard = FakeClipboard()
    clipboard.write_text(fixed)
    assert UndoService(history, clipboard).undo_last()
    assert clipboard.read_text() == original


def test_restore_original_refuses_a_fix_pasted_in_place(history: FixHistory) -> None:
    # A fix pasted in place never stays on the clipboard: the previous content is put back.
    pasted = FixRecord("layout_swap", "qwas", "ABC", 1.0, FixTarget.IN_PLACE)
    clipboard = FakeClipboard()
    clipboard.copy_from_another_application("ABC")
    service = UndoService(history, clipboard)

    assert not service.restore_original(pasted)
    assert clipboard.read_text() == "ABC"
    assert not clipboard.holds_own_text()
