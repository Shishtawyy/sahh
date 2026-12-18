"""General section of the settings window."""

from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import QCheckBox, QGroupBox, QLabel, QVBoxLayout, QWidget

from sahh.ui.presenters.general_settings import (
    GENERAL_SECTION_TITLE,
    START_WITH_WINDOWS_LABEL,
    GeneralSectionPresenter,
    GeneralSectionViewModel,
)

ERROR_ACCESSIBLE_NAME = "Startup setting error"
NOTE_ACCESSIBLE_NAME = "Startup setting note"


class QtGeneralSection(QGroupBox):
    """Options that concern the application as a whole."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the General settings section."""
        super().__init__(GENERAL_SECTION_TITLE, parent)
        self.setAccessibleName(GENERAL_SECTION_TITLE)
        self._presenter: GeneralSectionPresenter | None = None

        self._start_checkbox = QCheckBox(START_WITH_WINDOWS_LABEL, self)
        self._start_checkbox.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._start_checkbox.setAccessibleName(START_WITH_WINDOWS_LABEL)
        self._start_checkbox.toggled.connect(self._handle_start_toggled)

        self._note_label = QLabel(self)
        self._note_label.setWordWrap(True)
        self._note_label.setAccessibleName(NOTE_ACCESSIBLE_NAME)
        self._note_label.setVisible(False)

        self._error_label = QLabel(self)
        self._error_label.setWordWrap(True)
        self._error_label.setAccessibleName(ERROR_ACCESSIBLE_NAME)
        self._error_label.setVisible(False)

        layout = QVBoxLayout(self)
        layout.addWidget(self._start_checkbox)
        layout.addWidget(self._note_label)
        layout.addWidget(self._error_label)

    @property
    def start_checkbox(self) -> QCheckBox:
        """Checkbox for Start Sahh with Windows."""
        return self._start_checkbox

    @property
    def note_label(self) -> QLabel:
        """Label explaining why the option cannot be changed."""
        return self._note_label

    @property
    def error_label(self) -> QLabel:
        """Label showing why the startup entry could not be changed."""
        return self._error_label

    def bind_presenter(self, presenter: GeneralSectionPresenter) -> None:
        """Connect user interactions in this section to ``presenter``."""
        self._presenter = presenter

    def render_section(self, model: GeneralSectionViewModel) -> None:
        """Render ``model`` without triggering persistence."""
        self.setTitle(model.title)
        self.setAccessibleName(model.title)
        with QSignalBlocker(self._start_checkbox):
            self._start_checkbox.setText(model.start_label)
            self._start_checkbox.setAccessibleName(model.start_label)
            self._start_checkbox.setChecked(model.start_checked)
        self._start_checkbox.setEnabled(model.start_enabled)
        self._note_label.setText(model.note)
        self._note_label.setVisible(bool(model.note))
        self._error_label.setText(model.error)
        self._error_label.setVisible(bool(model.error))

    def _handle_start_toggled(self, checked: bool) -> None:  # noqa: FBT001
        if self._presenter is not None:
            self._presenter.set_start_with_windows(enabled=checked)
