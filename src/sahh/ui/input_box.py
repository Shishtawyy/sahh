"""Always-on-top Qt input box near the cursor for pre-shaping text."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QCloseEvent, QCursor, QGuiApplication, QKeyEvent
from PySide6.QtWidgets import QFrame, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from sahh.ui.presenters.input_box import InputBoxPresenter, InputBoxViewModel

INPUT_BOX_MARGIN = 8
CURSOR_OFFSET = 12
INPUT_BOX_WIDTH = 340
INPUT_BOX_EDITOR_HEIGHT = 88
# Tool keeps the popup off the taskbar; unlike Popup it avoids global input grabs that can
# dismiss the box when switching keyboard layouts mid-sentence.
INPUT_BOX_WINDOW_FLAGS = (
    Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
)


def input_box_position(cursor: QPoint, available: QRect, size: QSize) -> QPoint:
    """Return the top-left corner for an input box of ``size`` near ``cursor``."""
    left_limit = available.left() + INPUT_BOX_MARGIN
    right_limit = max(left_limit, available.right() + 1 - INPUT_BOX_MARGIN - size.width())
    top_limit = available.top() + INPUT_BOX_MARGIN
    bottom_limit = max(top_limit, available.bottom() + 1 - INPUT_BOX_MARGIN - size.height())
    x = cursor.x() + CURSOR_OFFSET
    y = cursor.y() + CURSOR_OFFSET
    return QPoint(
        min(max(x, left_limit), right_limit),
        min(max(y, top_limit), bottom_limit),
    )


class QtInputBox(QFrame):
    """Frameless always-on-top input box driven by ``InputBoxPresenter``."""

    def __init__(
        self,
        anchor: Callable[[], QPoint] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the pre-shaping input box.

        Args:
            anchor: Returns the cursor's screen position, defaulting to ``QCursor.pos``.
            parent: Optional parent widget.
        """
        super().__init__(parent, INPUT_BOX_WINDOW_FLAGS)
        self.setFrameShape(QFrame.Shape.Box)
        self.setFixedWidth(INPUT_BOX_WIDTH)
        self._anchor = anchor
        self._presenter: InputBoxPresenter | None = None

        self._editor = QPlainTextEdit(self)
        # Tab must move focus rather than inserting tabs and trapping keyboard-only navigation.
        self._editor.setTabChangesFocus(True)
        self._editor.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._editor.setFixedHeight(INPUT_BOX_EDITOR_HEIGHT)
        self._editor.installEventFilter(self)

        self._hint_label = QLabel(self)
        self._hint_label.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            INPUT_BOX_MARGIN,
            INPUT_BOX_MARGIN,
            INPUT_BOX_MARGIN,
            INPUT_BOX_MARGIN,
        )
        layout.addWidget(self._editor)
        layout.addWidget(self._hint_label)

    @property
    def editor(self) -> QPlainTextEdit:
        """Multi-line text editor inside the input box."""
        return self._editor

    @property
    def hint_label(self) -> QLabel:
        """Keyboard shortcut hint label below the editor."""
        return self._hint_label

    def bind_presenter(self, presenter: InputBoxPresenter) -> None:
        """Connect editor and window events to ``presenter``."""
        self._presenter = presenter

    def show_box(self, model: InputBoxViewModel) -> None:
        """Clear the editor, position near the cursor and focus the box."""
        self.setWindowTitle(model.title)
        self.setAccessibleName(model.title)
        self._editor.setAccessibleName(model.editor_accessible_name)
        self._editor.setPlaceholderText(model.placeholder_text)
        self._editor.clear()
        self._hint_label.setText(model.hint_text)
        self._hint_label.setAccessibleName(model.hint_text)
        self.adjustSize()
        self.move(self._position())
        self.focus_box()

    def focus_box(self) -> None:
        """Bring the input box to the front and focus the editor without clearing text."""
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        self._editor.setFocus()

    def hide_box(self) -> None:
        """Hide the input box."""
        self.hide()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Intercept Enter, Shift+Enter and Escape inside the multi-line editor."""
        if (
            watched is self._editor
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
        ):
            key = int(event.key())
            modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
            if key in {int(Qt.Key.Key_Return), int(Qt.Key.Key_Enter)}:
                if modifiers == Qt.KeyboardModifier.ShiftModifier:
                    # Qt inserts U+2028 on Shift+Return by default; line-by-line shaping expects LF.
                    self._editor.insertPlainText("\n")
                    return True
                if modifiers == Qt.KeyboardModifier.NoModifier:
                    if self._presenter is not None:
                        self._presenter.submit(self._editor.toPlainText())
                    return True
            if key == int(Qt.Key.Key_Escape) and modifiers == Qt.KeyboardModifier.NoModifier:
                if self._presenter is not None:
                    self._presenter.cancel()
                return True
        return super().eventFilter(watched, event)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Cancel on bare Escape when focus is outside the editor."""
        modifiers = event.modifiers() & ~Qt.KeyboardModifier.KeypadModifier
        if (
            int(event.key()) == int(Qt.Key.Key_Escape)
            and modifiers == Qt.KeyboardModifier.NoModifier
        ):
            event.accept()
            if self._presenter is not None:
                self._presenter.cancel()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        """Treat window closure while open as a cancellation so target focus is restored."""
        if self._presenter is not None and self._presenter.is_open:
            self._presenter.cancel()
        super().closeEvent(event)

    def _position(self) -> QPoint:
        cursor = self._anchor() if self._anchor is not None else QCursor.pos()
        screen = QGuiApplication.screenAt(cursor)
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        return input_box_position(cursor, screen.availableGeometry(), self.size())
