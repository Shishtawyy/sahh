"""Section-structured Qt settings window and Wrong-layout fix section view."""

from collections.abc import Sequence

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.ui.hotkey_recorder import QtHotkeyRecorderWidget
from sahh.ui.presenters.settings import (
    CLOSE_SETTINGS_TEXT,
    SETTINGS_WINDOW_TITLE,
    SWITCH_LAYOUT_LABEL,
    WRONG_LAYOUT_HOTKEY_LABEL,
    WRONG_LAYOUT_SECTION_TITLE,
    WrongLayoutSectionPresenter,
    WrongLayoutSectionViewModel,
)

SETTINGS_MIN_WIDTH = 360
ERROR_ACCESSIBLE_NAME = "Hotkey registration error"
CLOSE_ACCESSIBLE_NAME = "Close settings"


class QtWrongLayoutSection(QGroupBox):
    """Settings section hosting the wrong-layout hotkey recorder and layout-switch toggle."""

    def __init__(
        self,
        display_layout: KeyboardLayout | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the Wrong-layout fix settings section."""
        super().__init__(WRONG_LAYOUT_SECTION_TITLE, parent)
        self.setAccessibleName(WRONG_LAYOUT_SECTION_TITLE)
        self._presenter: WrongLayoutSectionPresenter | None = None

        self._hotkey_label = QLabel(WRONG_LAYOUT_HOTKEY_LABEL, self)
        self._recorder = QtHotkeyRecorderWidget(
            display_layout=display_layout,
            accessible_name=WRONG_LAYOUT_HOTKEY_LABEL,
            parent=self,
        )
        self._hotkey_label.setBuddy(self._recorder)

        self._error_label = QLabel(self)
        self._error_label.setWordWrap(True)
        self._error_label.setAccessibleName(ERROR_ACCESSIBLE_NAME)
        self._error_label.setVisible(False)

        self._switch_layout_checkbox = QCheckBox(SWITCH_LAYOUT_LABEL, self)
        self._switch_layout_checkbox.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._switch_layout_checkbox.setAccessibleName(SWITCH_LAYOUT_LABEL)
        self._switch_layout_checkbox.toggled.connect(self._handle_switch_toggled)

        self._recorder.set_hotkey_listener(self._handle_hotkey_recorded)
        self._recorder.set_focus_lost_listener(self._handle_recorder_focus_lost)

        layout = QVBoxLayout(self)
        layout.addWidget(self._hotkey_label)
        layout.addWidget(self._recorder)
        layout.addWidget(self._error_label)
        layout.addWidget(self._switch_layout_checkbox)

    @property
    def recorder(self) -> QtHotkeyRecorderWidget:
        """Embedded hotkey-recorder widget."""
        return self._recorder

    @property
    def error_label(self) -> QLabel:
        """Inline error label shown when global hotkey registration fails."""
        return self._error_label

    @property
    def switch_layout_checkbox(self) -> QCheckBox:
        """Checkbox toggling layout switching after a conversion."""
        return self._switch_layout_checkbox

    def bind_presenter(self, presenter: WrongLayoutSectionPresenter) -> None:
        """Connect user interactions in this section to ``presenter``."""
        self._presenter = presenter

    def render_section(self, model: WrongLayoutSectionViewModel) -> None:
        """Render ``model`` into the section's widgets without triggering persistence."""
        self.setTitle(model.title)
        self.setAccessibleName(model.title)
        self._hotkey_label.setText(model.hotkey_label)
        self._recorder.setAccessibleName(model.hotkey_label)
        self._recorder.setEnabled(model.hotkey_enabled)
        self._recorder.set_hotkey(model.active_hotkey)
        self._error_label.setText(model.hotkey_error)
        self._error_label.setVisible(bool(model.hotkey_error))
        with QSignalBlocker(self._switch_layout_checkbox):
            self._switch_layout_checkbox.setText(model.switch_layout_label)
            self._switch_layout_checkbox.setAccessibleName(model.switch_layout_label)
            self._switch_layout_checkbox.setChecked(model.switch_layout_checked)

    def _handle_hotkey_recorded(self, hotkey: Hotkey) -> None:
        if self._presenter is not None:
            self._presenter.apply_hotkey(hotkey)

    def _handle_recorder_focus_lost(self) -> None:
        if self._presenter is not None and self._recorder.recorded_hotkey is None:
            self._presenter.restore_active_hotkey()

    def _handle_switch_toggled(self, checked: bool) -> None:  # noqa: FBT001
        if self._presenter is not None:
            self._presenter.set_switch_layout_after_conversion(enabled=checked)


class QtSettingsWindow(QWidget):
    """Single-instance settings window laying out independent feature sections vertically."""

    def __init__(
        self,
        sections: Sequence[QWidget],
        title: str = SETTINGS_WINDOW_TITLE,
        parent: QWidget | None = None,
    ) -> None:
        """Build the settings window around ``sections``."""
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(title)
        self.setAccessibleName(title)
        self.setMinimumWidth(SETTINGS_MIN_WIDTH)

        self._sections = tuple(sections)
        self._close_button = QPushButton(CLOSE_SETTINGS_TEXT, self)
        self._close_button.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._close_button.setAccessibleName(CLOSE_ACCESSIBLE_NAME)
        self._close_button.clicked.connect(self.close)

        root = QVBoxLayout(self)
        for section in self._sections:
            section.setParent(self)
            root.addWidget(section)
        root.addStretch(1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self._close_button)
        root.addLayout(footer)

    @property
    def sections(self) -> tuple[QWidget, ...]:
        """Ordered section widgets hosted inside the settings window."""
        return self._sections

    @property
    def close_button(self) -> QPushButton:
        """Accessible button closing the settings window."""
        return self._close_button

    def is_open(self) -> bool:
        """Return whether the window is currently visible."""
        return self.isVisible()

    def present(self) -> None:
        """Un-minimize if needed, show the window and bring it to the front."""
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Close the settings window when bare Escape is pressed."""
        if (
            int(event.key()) == int(Qt.Key.Key_Escape)
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
        ):
            event.accept()
            self.close()
            return
        super().keyPressEvent(event)
