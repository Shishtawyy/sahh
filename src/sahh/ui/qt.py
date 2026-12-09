"""Thin Qt adapters and views for the system tray shell."""

from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from sahh.ui.icons import tray_icon_path
from sahh.ui.presenters.tray import SystemTheme, TrayViewModel


def color_scheme_to_theme(scheme: Qt.ColorScheme) -> SystemTheme:
    """Map Qt's ``ColorScheme`` to ``SystemTheme``, defaulting unknown schemes to light."""
    if scheme is Qt.ColorScheme.Dark:
        return SystemTheme.DARK
    return SystemTheme.LIGHT


class QtThemeSource:
    """``ThemeSource`` adapter backed by ``QStyleHints``."""

    def __init__(self, application: QGuiApplication) -> None:
        """Observe colour-scheme updates from ``application``."""
        self._hints = application.styleHints()
        self._subscribers: list[Callable[[SystemTheme], None]] = []
        self._connected = True
        self._hints.colorSchemeChanged.connect(self._on_color_scheme_changed)

    def current_theme(self) -> SystemTheme:
        """Return the active desktop theme."""
        return color_scheme_to_theme(self._hints.colorScheme())

    def subscribe(self, callback: Callable[[SystemTheme], None]) -> None:
        """Register ``callback`` for subsequent theme changes."""
        self._subscribers.append(callback)

    def close(self) -> None:
        """Disconnect the ``QStyleHints`` signal listener."""
        if self._connected:
            self._hints.colorSchemeChanged.disconnect(self._on_color_scheme_changed)
            self._connected = False
            self._subscribers.clear()

    def _on_color_scheme_changed(self, scheme: Qt.ColorScheme) -> None:
        theme = color_scheme_to_theme(scheme)
        for callback in list(self._subscribers):
            callback(theme)


class QtTrayView:
    """Thin ``QSystemTrayIcon`` and ``QMenu`` view driven by ``TrayPresenter``."""

    def __init__(self, icon_dir: Path | None = None) -> None:
        """Build the tray icon and context menu widgets."""
        self._icon_dir = icon_dir
        self._quit_handler: Callable[[], None] | None = None
        self._current_icon_path: Path | None = None
        # QSystemTrayIcon.setContextMenu does not take ownership of the QMenu, so the view
        # retains the menu and actions for the lifetime of the tray icon.
        self._menu = QMenu()
        self._header_action: QAction = self._menu.addAction("")
        self._menu.addSeparator()
        self._placeholder_action: QAction = self._menu.addAction("")
        self._menu.addSeparator()
        self._quit_action: QAction = self._menu.addAction("")
        self._quit_action.triggered.connect(self._handle_quit)

        self._tray_icon = QSystemTrayIcon()
        self._tray_icon.setContextMenu(self._menu)

    @property
    def tray_icon(self) -> QSystemTrayIcon:
        """Underlying ``QSystemTrayIcon`` widget."""
        return self._tray_icon

    @property
    def menu(self) -> QMenu:
        """Context menu attached to the tray icon."""
        return self._menu

    @property
    def current_icon_path(self) -> Path | None:
        """Path of the ``.ico`` file most recently applied to the tray icon."""
        return self._current_icon_path

    def set_quit_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the Quit action triggers."""
        self._quit_handler = handler

    def render(self, model: TrayViewModel) -> None:
        """Update menu items, tooltip and tray icon from ``model``."""
        self._header_action.setText(model.header_item.text)
        self._header_action.setEnabled(model.header_item.enabled)
        self._placeholder_action.setText(model.placeholder_item.text)
        self._placeholder_action.setEnabled(model.placeholder_item.enabled)
        self._quit_action.setText(model.quit_item.text)
        self._quit_action.setEnabled(model.quit_item.enabled)

        self._tray_icon.setToolTip(model.tooltip)
        icon_path = tray_icon_path(model.icon_variant, self._icon_dir)
        self._current_icon_path = icon_path
        self._tray_icon.setIcon(QIcon(str(icon_path)))

    def show(self) -> None:
        """Make the tray icon visible."""
        self._tray_icon.show()

    def hide(self) -> None:
        """Hide the tray icon."""
        self._tray_icon.hide()

    def close(self) -> None:
        """Hide and schedule deletion of the tray icon and context menu."""
        self._tray_icon.hide()
        self._tray_icon.deleteLater()
        self._menu.deleteLater()

    def _handle_quit(self) -> None:
        if self._quit_handler is not None:
            self._quit_handler()
