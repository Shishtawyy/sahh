import pytest
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from sahh.core.ports import RepairNotice
from sahh.ui.presenters.repair_prompt import RepairPromptPresenter
from sahh.ui.repair_prompt import PROMPT_MARGIN, QtRepairPrompt, prompt_position

NOTICE = RepairNotice("baked_repair", 0.9, "2 of 2 lines carry presentation forms", 8)
SCREEN = QRect(0, 0, 1920, 1040)
SIZE = QSize(300, 90)


@pytest.fixture
def prompt(qtbot: QtBot) -> tuple[QtRepairPrompt, RepairPromptPresenter]:
    view = QtRepairPrompt(anchor=lambda: QRect(1800, 1045, 24, 24))
    qtbot.addWidget(view)
    presenter = RepairPromptPresenter(view)
    view.bind_presenter(presenter)
    return view, presenter


def test_the_prompt_never_takes_focus(prompt: tuple[QtRepairPrompt, RepairPromptPresenter]) -> None:
    view, _ = prompt
    flags = view.windowFlags()
    assert flags & Qt.WindowType.WindowDoesNotAcceptFocus
    assert flags & Qt.WindowType.Tool
    assert flags & Qt.WindowType.FramelessWindowHint
    assert flags & Qt.WindowType.WindowStaysOnTopHint
    assert view.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert view.action_button.focusPolicy() == Qt.FocusPolicy.NoFocus
    assert view.dismiss_button.focusPolicy() == Qt.FocusPolicy.NoFocus


def test_an_offer_shows_its_texts_with_accessible_names(
    prompt: tuple[QtRepairPrompt, RepairPromptPresenter],
) -> None:
    view, presenter = prompt
    presenter.offer_fix(NOTICE, lambda: None)

    assert view.isVisible()
    assert view.message_label.text().startswith("The copied text looks broken")
    assert view.message_label.toolTip() == NOTICE.reason
    assert view.action_button.text() == "Fix"
    assert view.dismiss_button.text() == "Ignore"
    assert view.accessibleName() == "Clipboard repair"
    assert view.action_button.accessibleName() == "Fix"


def test_clicking_the_action_runs_it_and_closes_the_prompt(
    prompt: tuple[QtRepairPrompt, RepairPromptPresenter],
) -> None:
    view, presenter = prompt
    calls: list[str] = []
    presenter.offer_fix(NOTICE, lambda: calls.append("fix"))

    QTest.mouseClick(view.action_button, Qt.MouseButton.LeftButton)

    assert calls == ["fix"]
    assert not view.isVisible()


def test_ignore_closes_the_prompt_without_running_the_action(
    prompt: tuple[QtRepairPrompt, RepairPromptPresenter],
) -> None:
    view, presenter = prompt
    calls: list[str] = []
    presenter.offer_undo(NOTICE, lambda: calls.append("undo"))

    QTest.mouseClick(view.dismiss_button, Qt.MouseButton.LeftButton)

    assert calls == []
    assert not view.isVisible()


def test_the_prompt_expires_on_its_own(
    qtbot: QtBot, prompt: tuple[QtRepairPrompt, RepairPromptPresenter]
) -> None:
    view, _ = prompt
    presenter = RepairPromptPresenter(view, timeout_milliseconds=20)
    view.bind_presenter(presenter)
    calls: list[str] = []
    presenter.offer_fix(NOTICE, lambda: calls.append("fix"))

    qtbot.waitUntil(lambda: not view.isVisible(), timeout=1000)

    assert calls == []


def test_a_prompt_sits_above_a_tray_icon_at_the_bottom_of_the_screen() -> None:
    # The icon sits on the taskbar below the available area; its right edge is x = 1823.
    position = prompt_position(QRect(1800, 1045, 24, 24), SCREEN, SIZE)
    assert position == QPoint(1824 - 300, 1040 - PROMPT_MARGIN - 90)


def test_a_prompt_stays_inside_the_screen_near_its_right_edge() -> None:
    position = prompt_position(QRect(1910, 1045, 24, 24), SCREEN, SIZE)
    assert position.x() == 1920 - PROMPT_MARGIN - 300


def test_a_prompt_sits_below_a_tray_icon_at_the_top_of_the_screen() -> None:
    position = prompt_position(QRect(100, 0, 24, 24), SCREEN, SIZE)
    assert position == QPoint(PROMPT_MARGIN, 24 + PROMPT_MARGIN)


def test_without_a_tray_icon_position_the_prompt_takes_the_bottom_right_corner() -> None:
    for anchor in (None, QRect()):
        position = prompt_position(anchor, SCREEN, SIZE)
        assert position == QPoint(1920 - PROMPT_MARGIN - 300, 1040 - PROMPT_MARGIN - 90)
