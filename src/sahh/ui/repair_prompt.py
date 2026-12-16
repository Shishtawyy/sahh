"""Qt popup near the tray that offers a clipboard repair or its undo without taking focus."""

from collections.abc import Callable

from PySide6.QtCore import QPoint, QRect, QSize, Qt, QTimer
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sahh.ui.presenters.repair_prompt import RepairPromptPresenter, RepairPromptViewModel

PROMPT_MARGIN = 8
PROMPT_WIDTH = 320
# Tool keeps the prompt off the taskbar; WindowDoesNotAcceptFocus and WA_ShowWithoutActivating
# keep keyboard focus in the window the user copied from (design 2.2: the prompt does not take
# focus). The same action stays reachable by keyboard through the tray menu and the hotkey.
PROMPT_WINDOW_FLAGS = (
    Qt.WindowType.Tool
    | Qt.WindowType.FramelessWindowHint
    | Qt.WindowType.WindowStaysOnTopHint
    | Qt.WindowType.WindowDoesNotAcceptFocus
)


def prompt_position(anchor: QRect | None, available: QRect, size: QSize) -> QPoint:
    """Return the top-left corner for a prompt of ``size`` beside the tray icon ``anchor``.

    The prompt opens towards the middle of the screen from the edge that holds the icon, with
    its right side on the icon's right side, and stays inside ``available``. Without a known
    icon position it takes the bottom-right corner, where the Windows notification area is.
    """
    left_limit = available.left() + PROMPT_MARGIN
    right_limit = available.right() + 1 - PROMPT_MARGIN - size.width()
    top_limit = available.top() + PROMPT_MARGIN
    bottom_limit = available.bottom() + 1 - PROMPT_MARGIN - size.height()
    if anchor is None or anchor.isEmpty():
        return QPoint(right_limit, bottom_limit)
    x = anchor.right() + 1 - size.width()
    if anchor.center().y() >= available.center().y():
        y = anchor.top() - PROMPT_MARGIN - size.height()
    else:
        y = anchor.bottom() + 1 + PROMPT_MARGIN
    return QPoint(
        min(max(x, left_limit), right_limit),
        min(max(y, top_limit), bottom_limit),
    )


class QtRepairPrompt(QFrame):
    """Frameless, focus-free prompt driven by ``RepairPromptPresenter``."""

    def __init__(
        self,
        anchor: Callable[[], QRect | None] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the prompt.

        Args:
            anchor: Returns the tray icon's screen geometry, empty or ``None`` when unknown.
            parent: Optional parent widget.
        """
        super().__init__(parent, PROMPT_WINDOW_FLAGS)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFrameShape(QFrame.Shape.Box)
        self.setFixedWidth(PROMPT_WIDTH)
        self._anchor = anchor
        self._presenter: RepairPromptPresenter | None = None
        self._prompt_id = 0

        self._title_label = QLabel(self)
        title_font = self._title_label.font()
        title_font.setBold(True)
        self._title_label.setFont(title_font)
        self._message_label = QLabel(self)
        self._message_label.setWordWrap(True)
        self._action_button = QPushButton(self)
        self._dismiss_button = QPushButton(self)
        for button in (self._action_button, self._dismiss_button):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._action_button.clicked.connect(self._handle_action)
        self._dismiss_button.clicked.connect(self._handle_dismiss)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._handle_timeout)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._dismiss_button)
        buttons.addWidget(self._action_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self._title_label)
        layout.addWidget(self._message_label)
        layout.addLayout(buttons)

    @property
    def message_label(self) -> QLabel:
        """Label holding the prompt's message."""
        return self._message_label

    @property
    def action_button(self) -> QPushButton:
        """Button running the offered action: Fix or Undo."""
        return self._action_button

    @property
    def dismiss_button(self) -> QPushButton:
        """Button closing the prompt without side effects: Ignore or Dismiss."""
        return self._dismiss_button

    def bind_presenter(self, presenter: RepairPromptPresenter) -> None:
        """Connect the buttons and the expiry timer to ``presenter``."""
        self._presenter = presenter

    def show_prompt(self, model: RepairPromptViewModel) -> None:
        """Show ``model`` beside the tray icon and start its expiry timer."""
        self._prompt_id = model.prompt_id
        self.setAccessibleName(model.title)
        self._title_label.setText(model.title)
        self._message_label.setText(model.message)
        self._message_label.setToolTip(model.detail)
        self._message_label.setAccessibleName(model.message)
        self._message_label.setAccessibleDescription(model.detail)
        self._action_button.setText(model.action_text)
        self._action_button.setAccessibleName(model.action_text)
        self._dismiss_button.setText(model.dismiss_text)
        self._dismiss_button.setAccessibleName(model.dismiss_text)
        self.adjustSize()
        self.move(self._position())
        self.show()
        self._timer.start(model.timeout_milliseconds)

    def hide_prompt(self) -> None:
        """Hide the prompt and stop its timer."""
        self._timer.stop()
        self.hide()

    def _position(self) -> QPoint:
        anchor = self._anchor() if self._anchor is not None else None
        screen = None
        if anchor is not None and not anchor.isEmpty():
            screen = QGuiApplication.screenAt(anchor.center())
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return prompt_position(anchor, screen.availableGeometry(), self.size())

    def _handle_action(self) -> None:
        if self._presenter is not None:
            self._presenter.choose_action()

    def _handle_dismiss(self) -> None:
        if self._presenter is not None:
            self._presenter.choose_dismiss()

    def _handle_timeout(self) -> None:
        if self._presenter is not None:
            self._presenter.expire(self._prompt_id)
