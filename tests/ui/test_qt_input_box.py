import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from pytestqt.qtbot import QtBot

from sahh.ui.input_box import CURSOR_OFFSET, INPUT_BOX_MARGIN, QtInputBox, input_box_position
from sahh.ui.presenters.input_box import (
    INPUT_BOX_TITLE,
    INPUT_EDITOR_ACCESSIBLE_NAME,
    INPUT_HINT_TEXT,
    InputBoxPresenter,
)

SCREEN = QRect(0, 0, 1920, 1080)
SIZE = QSize(340, 130)


def _type_unicode(target: QWidget, text: str) -> None:
    for character in text:
        press = QKeyEvent(
            QEvent.Type.KeyPress,
            0,
            Qt.KeyboardModifier.NoModifier,
            character,
        )
        release = QKeyEvent(
            QEvent.Type.KeyRelease,
            0,
            Qt.KeyboardModifier.NoModifier,
            character,
        )
        QApplication.sendEvent(target, press)
        QApplication.sendEvent(target, release)


@pytest.fixture
def box(qtbot: QtBot) -> tuple[QtInputBox, InputBoxPresenter]:
    view = QtInputBox(anchor=lambda: QPoint(400, 300))
    qtbot.addWidget(view)
    presenter = InputBoxPresenter(view)
    view.bind_presenter(presenter)
    return view, presenter


def test_input_box_position_places_near_cursor_and_clamps_to_screen_edges() -> None:
    assert input_box_position(QPoint(400, 300), SCREEN, SIZE) == QPoint(
        400 + CURSOR_OFFSET,
        300 + CURSOR_OFFSET,
    )
    assert input_box_position(QPoint(1915, 1075), SCREEN, SIZE) == QPoint(
        1920 - INPUT_BOX_MARGIN - SIZE.width(),
        1080 - INPUT_BOX_MARGIN - SIZE.height(),
    )
    assert input_box_position(QPoint(-50, -50), SCREEN, SIZE) == QPoint(
        INPUT_BOX_MARGIN,
        INPUT_BOX_MARGIN,
    )


def test_box_is_always_on_top_keyboard_accessible_and_does_not_trap_tab(
    box: tuple[QtInputBox, InputBoxPresenter],
) -> None:
    view, presenter = box
    presenter.open(lambda _text: None, lambda: None)

    flags = view.windowFlags()
    assert flags & Qt.WindowType.WindowStaysOnTopHint
    assert flags & Qt.WindowType.Tool
    assert not (flags & Qt.WindowType.WindowDoesNotAcceptFocus)
    assert view.isVisible()
    assert view.accessibleName() == INPUT_BOX_TITLE
    assert view.editor.accessibleName() == INPUT_EDITOR_ACCESSIBLE_NAME
    assert view.hint_label.accessibleName() == INPUT_HINT_TEXT
    assert view.editor.tabChangesFocus()


def test_shift_enter_inserts_newline_and_enter_submits_and_hides(
    box: tuple[QtInputBox, InputBoxPresenter],
) -> None:
    view, presenter = box
    submitted: list[str] = []
    presenter.open(submitted.append, lambda: None)

    _type_unicode(view.editor, "مرحبا")
    QTest.keyClick(view.editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    _type_unicode(view.editor, "بالعالم")
    assert "\u2028" not in view.editor.toPlainText()
    assert view.editor.toPlainText() == "مرحبا\nبالعالم"

    QTest.keyClick(view.editor, Qt.Key.Key_Return)

    assert submitted == ["مرحبا\nبالعالم"]
    assert not view.isVisible()


def test_keypad_enter_submits_text(box: tuple[QtInputBox, InputBoxPresenter]) -> None:
    view, presenter = box
    submitted: list[str] = []
    presenter.open(submitted.append, lambda: None)

    _type_unicode(view.editor, "سلام")
    QTest.keyClick(view.editor, Qt.Key.Key_Enter, Qt.KeyboardModifier.KeypadModifier)

    assert submitted == ["سلام"]
    assert not view.isVisible()


def test_escape_and_window_close_cancel_without_double_firing(
    box: tuple[QtInputBox, InputBoxPresenter],
) -> None:
    view, presenter = box
    cancelled: list[str] = []

    presenter.open(lambda _text: None, lambda: cancelled.append("esc"))
    _type_unicode(view.editor, "نص")
    QTest.keyClick(view.editor, Qt.Key.Key_Escape)

    assert cancelled == ["esc"]
    assert not view.isVisible()

    presenter.open(lambda _text: None, lambda: cancelled.append("frame-esc"))
    QTest.keyClick(view, Qt.Key.Key_Escape)

    assert cancelled == ["esc", "frame-esc"]
    assert not view.isVisible()

    presenter.open(lambda _text: None, lambda: cancelled.append("close"))
    assert view.editor.toPlainText() == ""
    view.close()

    assert cancelled == ["esc", "frame-esc", "close"]
    assert not view.isVisible()


def test_reopening_while_open_focuses_without_clearing_typed_text(
    box: tuple[QtInputBox, InputBoxPresenter],
) -> None:
    view, presenter = box
    submitted: list[str] = []
    presenter.open(submitted.append, lambda: None)

    _type_unicode(view.editor, "قيد الكتابة")
    presenter.open(submitted.append, lambda: None)

    assert view.isVisible()
    assert view.editor.toPlainText() == "قيد الكتابة"
