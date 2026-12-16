"""Clipboard repair section of the settings window."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QComboBox, QFormLayout, QGroupBox, QLabel, QSpinBox, QWidget

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.policy import ClipboardMode
from sahh.ui.hotkey_recorder import QtHotkeyRecorderWidget
from sahh.ui.presenters.clipboard_settings import (
    ASK_THRESHOLD_LABEL,
    AUTO_FIX_THRESHOLD_LABEL,
    CLIPBOARD_HOTKEY_LABEL,
    CLIPBOARD_REPAIR_SECTION_TITLE,
    MAX_THRESHOLD_PERCENT,
    MIN_THRESHOLD_PERCENT,
    MODE_LABEL,
    MODE_TEXTS,
    ClipboardRepairSectionPresenter,
    ClipboardRepairSectionViewModel,
)

PERCENT_SUFFIX = "%"
THRESHOLD_STEP = 5
ERROR_ACCESSIBLE_NAME = "Clipboard hotkey registration error"


class QtClipboardRepairSection(QGroupBox):
    """Mode, Ask first and Auto-fix thresholds, and the Fix clipboard hotkey."""

    def __init__(
        self,
        display_layout: KeyboardLayout | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the Clipboard repair settings section."""
        super().__init__(CLIPBOARD_REPAIR_SECTION_TITLE, parent)
        self.setAccessibleName(CLIPBOARD_REPAIR_SECTION_TITLE)
        self._presenter: ClipboardRepairSectionPresenter | None = None

        self._mode_combo = QComboBox(self)
        for mode, text in MODE_TEXTS.items():
            self._mode_combo.addItem(text, mode.value)
        self._mode_combo.setAccessibleName(MODE_LABEL)
        self._mode_combo.currentIndexChanged.connect(self._handle_mode_changed)

        self._ask_spin = self._threshold_spin(ASK_THRESHOLD_LABEL)
        self._ask_spin.valueChanged.connect(self._handle_ask_changed)
        self._auto_fix_spin = self._threshold_spin(AUTO_FIX_THRESHOLD_LABEL)
        self._auto_fix_spin.valueChanged.connect(self._handle_auto_fix_changed)

        self._recorder = QtHotkeyRecorderWidget(
            display_layout=display_layout,
            accessible_name=CLIPBOARD_HOTKEY_LABEL,
            parent=self,
        )
        self._recorder.set_hotkey_listener(self._handle_hotkey_recorded)
        self._recorder.set_focus_lost_listener(self._handle_recorder_focus_lost)

        self._error_label = QLabel(self)
        self._error_label.setWordWrap(True)
        self._error_label.setAccessibleName(ERROR_ACCESSIBLE_NAME)
        self._error_label.setVisible(False)

        self._layout = QFormLayout(self)
        self._layout.addRow(MODE_LABEL, self._mode_combo)
        self._layout.addRow(ASK_THRESHOLD_LABEL, self._ask_spin)
        self._layout.addRow(AUTO_FIX_THRESHOLD_LABEL, self._auto_fix_spin)
        self._layout.addRow(CLIPBOARD_HOTKEY_LABEL, self._recorder)
        self._layout.addRow(self._error_label)

    @property
    def mode_combo(self) -> QComboBox:
        """Choice of Off, Ask first and Auto-fix."""
        return self._mode_combo

    @property
    def ask_threshold_spin(self) -> QSpinBox:
        """Ask first threshold in percent."""
        return self._ask_spin

    @property
    def auto_fix_threshold_spin(self) -> QSpinBox:
        """Auto-fix threshold in percent."""
        return self._auto_fix_spin

    @property
    def recorder(self) -> QtHotkeyRecorderWidget:
        """Recorder of the Fix clipboard hotkey."""
        return self._recorder

    @property
    def error_label(self) -> QLabel:
        """Inline error shown when the hotkey cannot be registered."""
        return self._error_label

    def bind_presenter(self, presenter: ClipboardRepairSectionPresenter) -> None:
        """Connect user interactions in this section to ``presenter``."""
        self._presenter = presenter

    def render_section(self, model: ClipboardRepairSectionViewModel) -> None:
        """Render ``model`` without saving anything."""
        self.setTitle(model.title)
        self.setAccessibleName(model.title)
        with QSignalBlocker(self._mode_combo):
            self._mode_combo.setCurrentIndex(self._mode_combo.findData(model.selected_mode.value))
        with QSignalBlocker(self._ask_spin):
            self._ask_spin.setValue(model.ask_threshold_percent)
        with QSignalBlocker(self._auto_fix_spin):
            self._auto_fix_spin.setValue(model.auto_fix_threshold_percent)
        self._recorder.setEnabled(model.hotkey_enabled)
        self._recorder.set_hotkey(model.active_hotkey)
        self._error_label.setText(model.hotkey_error)
        self._error_label.setVisible(bool(model.hotkey_error))

    def _threshold_spin(self, label: str) -> QSpinBox:
        spin = QSpinBox(self)
        spin.setRange(MIN_THRESHOLD_PERCENT, MAX_THRESHOLD_PERCENT)
        spin.setSingleStep(THRESHOLD_STEP)
        spin.setSuffix(PERCENT_SUFFIX)
        spin.setAccessibleName(label)
        spin.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        return spin

    def _handle_mode_changed(self, index: int) -> None:
        if self._presenter is not None and index >= 0:
            self._presenter.set_mode(ClipboardMode(self._mode_combo.itemData(index)))

    def _handle_ask_changed(self, value: int) -> None:
        if self._presenter is not None:
            self._presenter.set_ask_threshold_percent(value)

    def _handle_auto_fix_changed(self, value: int) -> None:
        if self._presenter is not None:
            self._presenter.set_auto_fix_threshold_percent(value)

    def _handle_hotkey_recorded(self, hotkey: Hotkey) -> None:
        if self._presenter is not None:
            self._presenter.apply_hotkey(hotkey)

    def _handle_recorder_focus_lost(self) -> None:
        if self._presenter is not None:
            self._presenter.restore_active_hotkey()
