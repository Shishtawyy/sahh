"""Input box section of the settings window."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QGroupBox, QLabel, QWidget

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.shaping import ShapingMode
from sahh.ui.hotkey_recorder import QtHotkeyRecorderWidget
from sahh.ui.presenters.input_box_settings import (
    INPUT_BOX_HOTKEY_LABEL,
    INPUT_BOX_SECTION_TITLE,
    SHAPING_MODE_LABEL,
    SHAPING_MODE_TEXTS,
    InputBoxSectionPresenter,
    InputBoxSectionViewModel,
)

ERROR_ACCESSIBLE_NAME = "Input box hotkey registration error"


class QtInputBoxSection(QGroupBox):
    """Input-box hotkey recorder and output shaping mode choice."""

    def __init__(
        self,
        display_layout: KeyboardLayout | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the Input box settings section."""
        super().__init__(INPUT_BOX_SECTION_TITLE, parent)
        self.setAccessibleName(INPUT_BOX_SECTION_TITLE)
        self._presenter: InputBoxSectionPresenter | None = None

        self._recorder = QtHotkeyRecorderWidget(
            display_layout=display_layout,
            accessible_name=INPUT_BOX_HOTKEY_LABEL,
            parent=self,
        )
        self._recorder.set_hotkey_listener(self._handle_hotkey_recorded)
        self._recorder.set_focus_lost_listener(self._handle_recorder_focus_lost)

        self._error_label = QLabel(self)
        self._error_label.setWordWrap(True)
        self._error_label.setAccessibleName(ERROR_ACCESSIBLE_NAME)
        self._error_label.setVisible(False)

        self._mode_combo = QComboBox(self)
        for mode, text in SHAPING_MODE_TEXTS.items():
            self._mode_combo.addItem(text, mode.value)
        self._mode_combo.setAccessibleName(SHAPING_MODE_LABEL)
        self._mode_combo.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._mode_combo.currentIndexChanged.connect(self._handle_mode_changed)

        self._layout = QFormLayout(self)
        self._layout.addRow(INPUT_BOX_HOTKEY_LABEL, self._recorder)
        self._layout.addRow(self._error_label)
        self._layout.addRow(SHAPING_MODE_LABEL, self._mode_combo)

    @property
    def recorder(self) -> QtHotkeyRecorderWidget:
        """Recorder of the input-box global hotkey."""
        return self._recorder

    @property
    def error_label(self) -> QLabel:
        """Inline error shown when the hotkey cannot be registered."""
        return self._error_label

    @property
    def mode_combo(self) -> QComboBox:
        """Choice of visual-order or logical-order shaping output."""
        return self._mode_combo

    def bind_presenter(self, presenter: InputBoxSectionPresenter) -> None:
        """Connect user interactions in this section to ``presenter``."""
        self._presenter = presenter

    def render_section(self, model: InputBoxSectionViewModel) -> None:
        """Render ``model`` without persisting settings."""
        self.setTitle(model.title)
        self.setAccessibleName(model.title)
        self._recorder.setAccessibleName(model.hotkey_label)
        self._recorder.setEnabled(model.hotkey_enabled)
        self._recorder.set_hotkey(model.active_hotkey)
        self._error_label.setText(model.hotkey_error)
        self._error_label.setVisible(bool(model.hotkey_error))
        with QSignalBlocker(self._mode_combo):
            self._mode_combo.setAccessibleName(model.mode_label)
            self._mode_combo.setCurrentIndex(self._mode_combo.findData(model.selected_mode.value))

    def _handle_mode_changed(self, index: int) -> None:
        if self._presenter is not None and index >= 0:
            self._presenter.set_mode(ShapingMode(self._mode_combo.itemData(index)))

    def _handle_hotkey_recorded(self, hotkey: Hotkey) -> None:
        if self._presenter is not None:
            self._presenter.apply_hotkey(hotkey)

    def _handle_recorder_focus_lost(self) -> None:
        if self._presenter is not None:
            self._presenter.restore_active_hotkey()
