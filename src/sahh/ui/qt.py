"""Thin Qt adapters, native event filter and tray view for the desktop shell."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import SupportsInt

from PySide6.QtCore import QAbstractNativeEventFilter, QByteArray, Qt
from PySide6.QtGui import QAction, QGuiApplication, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from sahh.ui.icons import tray_icon_path
from sahh.ui.presenters.history import (
    EMPTY_HISTORY_TEXT,
    RECENT_FIXES_TEXT,
    HistoryMenuViewModel,
)
from sahh.ui.presenters.tray import SystemTheme, TrayViewModel

WINDOWS_MSG_EVENT_TYPE = b"windows_generic_MSG"


def _escape_mnemonic(text: str) -> str:
    return text.replace("&", "&&")


def color_scheme_to_theme(scheme: Qt.ColorScheme) -> SystemTheme:
    """Map Qt's ``ColorScheme`` to ``SystemTheme``, defaulting unknown schemes to light."""
    if scheme is Qt.ColorScheme.Dark:
        return SystemTheme.DARK
    return SystemTheme.LIGHT


@dataclass(frozen=True, slots=True)
class HistoryHandlers:
    """Callbacks connecting ``QtTrayView``'s Recent fixes submenu to ``HistoryMenuPresenter``."""

    on_about_to_show: Callable[[], None]
    on_restore_original: Callable[[int], object]
    on_copy_original: Callable[[int], object]
    on_copy_fixed: Callable[[int], object]


class QtNativeHotkeyFilter(QAbstractNativeEventFilter):
    """Forwards Win32 ``MSG`` pointer addresses from Qt's event loop to an adapter callback."""

    def __init__(self, dispatch_message: Callable[[int], bool]) -> None:
        """Create a filter delegating ``windows_generic_MSG`` addresses to ``dispatch_message``."""
        super().__init__()
        self._dispatch_message = dispatch_message

    def nativeEventFilter(  # noqa: N802
        self,
        event_type: QByteArray | bytes | bytearray | memoryview,
        message: SupportsInt,
    ) -> tuple[bool, int]:
        """Inspect native platform messages without importing ``ctypes`` in ``sahh.ui``."""
        raw_type = event_type.data() if isinstance(event_type, QByteArray) else bytes(event_type)
        if raw_type == WINDOWS_MSG_EVENT_TYPE:
            handled = self._dispatch_message(int(message))
            return handled, 0
        return False, 0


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
        self._settings_handler: Callable[[], None] | None = None
        self._fix_clipboard_handler: Callable[[], None] | None = None
        self._about_handler: Callable[[], None] | None = None
        self._report_bug_handler: Callable[[], None] | None = None
        self._history_handlers: HistoryHandlers | None = None
        self._current_icon_path: Path | None = None
        # QSystemTrayIcon.setContextMenu does not take ownership of the QMenu, so the view
        # retains the menu and actions for the lifetime of the tray icon.
        self._menu = QMenu()
        self._header_action: QAction = self._menu.addAction("")
        self._menu.addSeparator()
        self._hotkey_status_action: QAction = self._menu.addAction("")
        self._fix_clipboard_action: QAction = self._menu.addAction("")
        self._fix_clipboard_action.triggered.connect(self._handle_fix_clipboard)
        self._menu.addSeparator()
        self._recent_fixes_menu = QMenu(RECENT_FIXES_TEXT, self._menu)
        self._recent_fixes_menu.aboutToShow.connect(self._handle_recent_fixes_about_to_show)
        self._recent_fixes_action: QAction = self._menu.addMenu(self._recent_fixes_menu)
        self._settings_action: QAction = self._menu.addAction("")
        self._settings_action.triggered.connect(self._handle_open_settings)
        self._about_action: QAction = self._menu.addAction("")
        self._about_action.triggered.connect(self._handle_about)
        self._report_bug_action: QAction = self._menu.addAction("")
        self._report_bug_action.triggered.connect(self._handle_report_bug)
        self._menu.addSeparator()
        self._quit_action: QAction = self._menu.addAction("")
        self._quit_action.triggered.connect(self._handle_quit)

        self.render_history(HistoryMenuViewModel(title=RECENT_FIXES_TEXT, entries=()))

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
    def recent_fixes_menu(self) -> QMenu:
        """Submenu populated on demand with recent session fixes."""
        return self._recent_fixes_menu

    @property
    def current_icon_path(self) -> Path | None:
        """Path of the ``.ico`` file most recently applied to the tray icon."""
        return self._current_icon_path

    def set_quit_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the Quit action triggers."""
        self._quit_handler = handler

    def set_settings_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the Settings action triggers."""
        self._settings_handler = handler

    def set_about_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the About action triggers."""
        self._about_handler = handler

    def set_report_bug_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the Report a bug action triggers."""
        self._report_bug_handler = handler

    def set_fix_clipboard_handler(self, handler: Callable[[], None]) -> None:
        """Set the callback invoked when the Fix clipboard action triggers."""
        self._fix_clipboard_handler = handler

    def set_history_handlers(self, handlers: HistoryHandlers) -> None:
        """Set the callbacks invoked when the Recent fixes submenu opens or runs an action."""
        self._history_handlers = handlers

    def notify(self, title: str, message: str) -> None:
        """Show a non-intrusive tray message when supported by the platform."""
        if self._tray_icon.supportsMessages():
            self._tray_icon.showMessage(title, message, QSystemTrayIcon.MessageIcon.Warning)

    def render(self, model: TrayViewModel) -> None:
        """Update menu items, tooltip and tray icon from ``model``."""
        self._header_action.setText(model.header_item.text)
        self._header_action.setEnabled(model.header_item.enabled)
        self._hotkey_status_action.setText(model.hotkey_status_item.text)
        self._hotkey_status_action.setEnabled(model.hotkey_status_item.enabled)
        self._fix_clipboard_action.setText(_escape_mnemonic(model.fix_clipboard_item.text))
        self._fix_clipboard_action.setEnabled(model.fix_clipboard_item.enabled)
        self._recent_fixes_menu.setTitle(_escape_mnemonic(model.recent_fixes_item.text))
        self._recent_fixes_action.setEnabled(model.recent_fixes_item.enabled)
        self._settings_action.setText(model.settings_item.text)
        self._settings_action.setEnabled(model.settings_item.enabled)
        self._about_action.setText(_escape_mnemonic(model.about_item.text))
        self._about_action.setEnabled(model.about_item.enabled)
        self._report_bug_action.setText(_escape_mnemonic(model.report_bug_item.text))
        self._report_bug_action.setEnabled(model.report_bug_item.enabled)
        self._quit_action.setText(model.quit_item.text)
        self._quit_action.setEnabled(model.quit_item.enabled)

        self._tray_icon.setToolTip(model.tooltip)
        icon_path = tray_icon_path(model.icon_variant, self._icon_dir)
        self._current_icon_path = icon_path
        self._tray_icon.setIcon(QIcon(str(icon_path)))

    def render_history(self, model: HistoryMenuViewModel) -> None:
        """Rebuild the Recent fixes submenu from ``model``."""
        self._recent_fixes_menu.setTitle(_escape_mnemonic(model.title))
        self._recent_fixes_menu.clear()
        # QMenu.clear() removes submenu actions without destroying child QMenu widgets; detaching
        # and deleting them releases menu resources and evicted preview text immediately.
        for child_menu in self._recent_fixes_menu.findChildren(
            QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly
        ):
            child_menu.setParent(None)
            child_menu.deleteLater()
        if not model.entries:
            empty_action = self._recent_fixes_menu.addAction(
                _escape_mnemonic(model.empty_text or EMPTY_HISTORY_TEXT)
            )
            empty_action.setEnabled(False)
            return

        for entry in model.entries:
            entry_menu = self._recent_fixes_menu.addMenu(_escape_mnemonic(entry.label))
            if entry.restore_available:
                restore_action = entry_menu.addAction(_escape_mnemonic(entry.restore_text))
                restore_action.setEnabled(entry.actions_enabled)
                self._connect_entry_action(
                    restore_action, entry.index, self._handle_restore_original
                )

            copy_original_action = entry_menu.addAction(_escape_mnemonic(entry.copy_original_text))
            copy_original_action.setEnabled(entry.actions_enabled)
            self._connect_entry_action(
                copy_original_action, entry.index, self._handle_copy_original
            )

            copy_fixed_action = entry_menu.addAction(_escape_mnemonic(entry.copy_fixed_text))
            copy_fixed_action.setEnabled(entry.actions_enabled)
            self._connect_entry_action(copy_fixed_action, entry.index, self._handle_copy_fixed)

    def _connect_entry_action(
        self,
        action: QAction,
        index: int,
        callback: Callable[[int], None],
    ) -> None:
        def invoke(_checked: bool = False) -> None:  # noqa: FBT001, FBT002
            callback(index)

        action.triggered.connect(invoke)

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

    def _handle_recent_fixes_about_to_show(self) -> None:
        if self._history_handlers is not None:
            self._history_handlers.on_about_to_show()

    def _handle_restore_original(self, index: int) -> None:
        if self._history_handlers is not None:
            self._history_handlers.on_restore_original(index)

    def _handle_copy_original(self, index: int) -> None:
        if self._history_handlers is not None:
            self._history_handlers.on_copy_original(index)

    def _handle_copy_fixed(self, index: int) -> None:
        if self._history_handlers is not None:
            self._history_handlers.on_copy_fixed(index)

    def _handle_fix_clipboard(self) -> None:
        if self._fix_clipboard_handler is not None:
            self._fix_clipboard_handler()

    def _handle_open_settings(self) -> None:
        if self._settings_handler is not None:
            self._settings_handler()

    def _handle_about(self) -> None:
        if self._about_handler is not None:
            self._about_handler()

    def _handle_report_bug(self) -> None:
        if self._report_bug_handler is not None:
            self._report_bug_handler()

    def _handle_quit(self) -> None:
        if self._quit_handler is not None:
            self._quit_handler()
