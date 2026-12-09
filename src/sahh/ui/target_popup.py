"""Popup list near the cursor for choosing a target keyboard layout."""

from collections.abc import Sequence

from PySide6.QtCore import QEvent, QObject, QPoint, Qt
from PySide6.QtGui import QCursor, QKeyEvent
from PySide6.QtWidgets import QDialog, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from sahh.core.layout import KeyboardLayout
from sahh.ui.presenters.target_picker import TargetPickerPresenter, TargetPickerViewModel

POPUP_MIN_WIDTH = 200
POPUP_MARGIN = 4


class QtTargetPopup(QDialog):
    """Frameless popup list navigated with Up/Down/Enter/Esc or mouse clicks."""

    def __init__(
        self,
        candidates: Sequence[KeyboardLayout],
        anchor: QPoint | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the popup near ``anchor`` (defaulting to the current cursor position)."""
        super().__init__(
            parent,
            (
                Qt.WindowType.Popup
                | Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.WindowStaysOnTopHint
            ),
        )
        self.setAccessibleName("Target keyboard layout")
        self.setMinimumWidth(POPUP_MIN_WIDTH)

        self._list_widget = QListWidget(self)
        self._list_widget.setAccessibleName("Available keyboard layouts")
        self._list_widget.installEventFilter(self)
        self._list_widget.itemClicked.connect(self._on_item_clicked)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(POPUP_MARGIN, POPUP_MARGIN, POPUP_MARGIN, POPUP_MARGIN)
        layout.addWidget(self._list_widget)

        self._presenter = TargetPickerPresenter(view=self, candidates=candidates)
        self._presenter.start()

        position = anchor if anchor is not None else QCursor.pos()
        self.move(position)
        self._list_widget.setFocus()

    @property
    def list_widget(self) -> QListWidget:
        """Underlying list widget."""
        return self._list_widget

    def apply_view_model(self, model: TargetPickerViewModel) -> None:
        """Populate list items and highlight ``model.selected_index``."""
        self._list_widget.clear()
        for option in model.options:
            self._list_widget.addItem(QListWidgetItem(option.label))
        if 0 <= model.selected_index < self._list_widget.count():
            self._list_widget.setCurrentRow(model.selected_index)

    def dismiss(self) -> None:
        """Close the popup without selecting a layout."""
        self.reject()

    def chosen_layout(self) -> KeyboardLayout | None:
        """Return the confirmed ``KeyboardLayout``, or ``None`` if dismissed."""
        return self._presenter.chosen

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        """Intercept arrow, Enter and Escape keys on the list widget."""
        if (
            watched is self._list_widget
            and isinstance(event, QKeyEvent)
            and event.type() == QEvent.Type.KeyPress
        ):
            key = int(event.key())
            if key == int(Qt.Key.Key_Down):
                self._presenter.move_selection(1)
                return True
            if key == int(Qt.Key.Key_Up):
                self._presenter.move_selection(-1)
                return True
            if key in {int(Qt.Key.Key_Return), int(Qt.Key.Key_Enter)}:
                self._presenter.confirm_current()
                return True
            if key == int(Qt.Key.Key_Escape):
                self._presenter.cancel()
                return True
        return super().eventFilter(watched, event)

    def _on_item_clicked(self, item: QListWidgetItem) -> None:
        self._presenter.select_index(self._list_widget.row(item))


class QtTargetLayoutPicker:
    """``TargetLayoutPicker`` port implementation running ``QtTargetPopup`` modally."""

    def choose_target(self, candidates: Sequence[KeyboardLayout]) -> KeyboardLayout | None:
        """Open ``QtTargetPopup`` near the cursor and return the user's choice."""
        popup = QtTargetPopup(candidates)
        popup.exec()
        return popup.chosen_layout()
