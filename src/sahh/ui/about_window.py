"""About window of the tray application."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from sahh.ui.presenters.about import (
    ABOUT_TITLE,
    CHECK_FOR_UPDATES_TEXT,
    CLOSE_ABOUT_TEXT,
    AboutPresenter,
    AboutViewModel,
)

ABOUT_MIN_WIDTH = 360
CLOSE_ACCESSIBLE_NAME = "Close About"
NAME_POINT_SIZE = 16


class QtAboutWindow(QWidget):
    """Single window with the product name, the version and the Check for updates button."""

    def __init__(self, parent: QWidget | None = None) -> None:
        """Build the About window."""
        super().__init__(parent, Qt.WindowType.Window)
        self.setWindowTitle(ABOUT_TITLE)
        self.setAccessibleName(ABOUT_TITLE)
        self.setMinimumWidth(ABOUT_MIN_WIDTH)
        self._presenter: AboutPresenter | None = None

        self._name_label = QLabel(self)
        name_font = self._name_label.font()
        name_font.setPointSize(NAME_POINT_SIZE)
        name_font.setBold(True)
        self._name_label.setFont(name_font)
        self._version_label = QLabel(self)
        self._tagline_label = QLabel(self)
        self._tagline_label.setWordWrap(True)
        self._note_label = QLabel(self)
        self._note_label.setWordWrap(True)

        self._check_button = QPushButton(CHECK_FOR_UPDATES_TEXT, self)
        self._check_button.setAccessibleName(CHECK_FOR_UPDATES_TEXT)
        self._check_button.clicked.connect(self._handle_check_for_updates)
        self._close_button = QPushButton(CLOSE_ABOUT_TEXT, self)
        self._close_button.setAccessibleName(CLOSE_ACCESSIBLE_NAME)
        self._close_button.clicked.connect(self.close)

        footer = QHBoxLayout()
        footer.addWidget(self._check_button)
        footer.addStretch(1)
        footer.addWidget(self._close_button)
        root = QVBoxLayout(self)
        for widget in (
            self._name_label,
            self._version_label,
            self._tagline_label,
            self._note_label,
        ):
            root.addWidget(widget)
        root.addLayout(footer)

    @property
    def version_label(self) -> QLabel:
        """Label with the installed version."""
        return self._version_label

    @property
    def note_label(self) -> QLabel:
        """Label explaining that the application makes no network requests."""
        return self._note_label

    @property
    def check_button(self) -> QPushButton:
        """Button that opens the releases page."""
        return self._check_button

    @property
    def close_button(self) -> QPushButton:
        """Button that closes the window."""
        return self._close_button

    def bind_presenter(self, presenter: AboutPresenter) -> None:
        """Connect user interactions in this window to ``presenter``."""
        self._presenter = presenter

    def render_about(self, model: AboutViewModel) -> None:
        """Render ``model`` into the window's widgets."""
        self.setWindowTitle(model.title)
        self.setAccessibleName(model.title)
        self._name_label.setText(model.product_name)
        self._version_label.setText(model.version_text)
        self._tagline_label.setText(model.tagline)
        self._note_label.setText(model.update_note)
        self._check_button.setText(model.check_for_updates_text)
        self._check_button.setAccessibleName(model.check_for_updates_text)
        self._close_button.setText(model.close_text)

    def present(self) -> None:
        """Un-minimize if needed, show the window and bring it to the front."""
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _handle_check_for_updates(self) -> None:
        if self._presenter is not None:
            self._presenter.check_for_updates()
