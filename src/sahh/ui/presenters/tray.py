"""Tray view model and presenter, independent of Qt."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.ui.presenters.history import RECENT_FIXES_TEXT
from sahh.version import format_version_label

logger = logging.getLogger(__name__)

PRODUCT_NAME = "Sahh"
HOTKEY_LABEL_PREFIX = "Wrong-layout fix"
HOTKEY_NOT_SET_TEXT = f"{HOTKEY_LABEL_PREFIX}: not set"
HOTKEY_UNAVAILABLE_TEXT = f"{HOTKEY_LABEL_PREFIX}: unavailable on this platform"
FIX_CLIPBOARD_TEXT = "Fix clipboard"
# Qt menus show the text after a tab in the shortcut column.
SHORTCUT_SEPARATOR = "\t"
SETTINGS_TEXT = "Settings\u2026"
ABOUT_TEXT = "About Sahh\u2026"
REPORT_BUG_TEXT = "Report a bug\u2026"
QUIT_TEXT = "Quit"


class SystemTheme(Enum):
    """Colour scheme of the desktop shell and taskbar."""

    LIGHT = "light"
    DARK = "dark"


class TrayIconVariant(Enum):
    """Foreground colour of the monochrome tray mark."""

    BLACK = "black"
    WHITE = "white"


def icon_for_theme(theme: SystemTheme) -> TrayIconVariant:
    """Return the tray icon variant with contrast against ``theme``."""
    if theme is SystemTheme.DARK:
        return TrayIconVariant.WHITE
    return TrayIconVariant.BLACK


class ThemeSource(Protocol):
    """Reads and observes the desktop colour scheme."""

    def current_theme(self) -> SystemTheme:
        """Return the active system theme."""
        ...

    def subscribe(self, callback: Callable[[SystemTheme], None]) -> None:
        """Call ``callback`` whenever the system theme changes."""
        ...


@dataclass(frozen=True, slots=True)
class MenuItemViewModel:
    """State of one entry in the tray context menu."""

    text: str
    enabled: bool


@dataclass(frozen=True, slots=True)
class TrayViewModel:
    """Complete presentation state of the system tray icon and menu."""

    tooltip: str
    icon_variant: TrayIconVariant
    header_item: MenuItemViewModel
    hotkey_status_item: MenuItemViewModel
    fix_clipboard_item: MenuItemViewModel
    recent_fixes_item: MenuItemViewModel
    settings_item: MenuItemViewModel
    about_item: MenuItemViewModel
    report_bug_item: MenuItemViewModel
    quit_item: MenuItemViewModel


@dataclass(frozen=True, slots=True)
class TrayHotkeyBinding:
    """Configuration connecting ``TrayPresenter`` to global-hotkey status display."""

    supported: bool = True
    initial_hotkey: Hotkey | None = None
    display_layout: KeyboardLayout | None = None


class TrayView(Protocol):
    """Thin view updated by ``TrayPresenter``."""

    def render(self, model: TrayViewModel) -> None:
        """Render ``model`` into the system tray icon and menu."""
        ...


class TrayPresenter:
    """Coordinates system theme updates, menu state, settings opening and quit requests."""

    def __init__(
        self,
        view: TrayView,
        theme_source: ThemeSource,
        on_quit: Callable[[], None],
        on_open_settings: Callable[[], None] | None = None,
        version_label: str | None = None,
    ) -> None:
        """Create a presenter for the system tray.

        Args:
            view: Target tray view.
            theme_source: Desktop colour-scheme observer.
            on_quit: Callback invoked when the user chooses Quit.
            on_open_settings: Callback invoked when the user chooses Settings.
            version_label: Header text override; defaults to ``Sahh <version>``.
        """
        self._view = view
        self._theme_source = theme_source
        self._on_quit = on_quit
        self._on_open_settings = on_open_settings
        self._on_fix_clipboard: Callable[[], None] | None = None
        self._on_about: Callable[[], None] | None = None
        self._on_report_bug: Callable[[], None] | None = None
        self._clipboard_hotkey: Hotkey | None = None
        self._header_text = (
            version_label if version_label is not None else format_version_label(PRODUCT_NAME)
        )
        self._hotkey_binding = TrayHotkeyBinding(supported=False)
        self._active_hotkey: Hotkey | None = None
        self._current_theme = SystemTheme.LIGHT

    def configure_hotkey(self, binding: TrayHotkeyBinding) -> None:
        """Attach hotkey status formatting before ``start``."""
        self._hotkey_binding = binding
        self._active_hotkey = binding.initial_hotkey

    def start(self) -> None:
        """Render the initial tray state and subscribe to theme changes."""
        self._render_for_theme(self._theme_source.current_theme())
        self._theme_source.subscribe(self._render_for_theme)

    def set_active_hotkey(self, hotkey: Hotkey | None) -> None:
        """Update the displayed active hotkey and re-render."""
        self._active_hotkey = hotkey
        self._render_for_theme(self._current_theme)

    def configure_fix_clipboard(self, on_fix_clipboard: Callable[[], None]) -> None:
        """Enable Fix clipboard before ``start``; without it the item stays disabled."""
        self._on_fix_clipboard = on_fix_clipboard

    def configure_about(self, on_about: Callable[[], None]) -> None:
        """Enable About before ``start``; without it the item stays disabled."""
        self._on_about = on_about

    def configure_report_bug(self, on_report_bug: Callable[[], None]) -> None:
        """Enable Report a bug before ``start``; without it the item stays disabled."""
        self._on_report_bug = on_report_bug

    def set_clipboard_hotkey(self, hotkey: Hotkey | None) -> None:
        """Update the clipboard repair hotkey shown beside Fix clipboard and re-render."""
        self._clipboard_hotkey = hotkey
        self._render_for_theme(self._current_theme)

    def request_fix_clipboard(self) -> None:
        """Handle the Fix clipboard menu action."""
        if self._on_fix_clipboard is not None:
            self._on_fix_clipboard()

    def request_about(self) -> None:
        """Handle the About menu action."""
        if self._on_about is not None:
            self._on_about()

    def request_report_bug(self) -> None:
        """Handle the Report a bug menu action."""
        if self._on_report_bug is not None:
            self._on_report_bug()

    def request_open_settings(self) -> None:
        """Handle the Settings menu action."""
        if self._on_open_settings is not None:
            self._on_open_settings()

    def request_quit(self) -> None:
        """Handle the Quit menu action."""
        logger.info("sahh-tray quit requested by user")
        self._on_quit()

    def _render_for_theme(self, theme: SystemTheme) -> None:
        self._current_theme = theme
        model = TrayViewModel(
            tooltip=self._header_text,
            icon_variant=icon_for_theme(theme),
            header_item=MenuItemViewModel(text=self._header_text, enabled=False),
            hotkey_status_item=MenuItemViewModel(text=self._hotkey_status_text(), enabled=False),
            fix_clipboard_item=MenuItemViewModel(
                text=self._fix_clipboard_text(), enabled=self._on_fix_clipboard is not None
            ),
            recent_fixes_item=MenuItemViewModel(text=RECENT_FIXES_TEXT, enabled=True),
            settings_item=MenuItemViewModel(text=SETTINGS_TEXT, enabled=True),
            about_item=MenuItemViewModel(text=ABOUT_TEXT, enabled=self._on_about is not None),
            report_bug_item=MenuItemViewModel(
                text=REPORT_BUG_TEXT, enabled=self._on_report_bug is not None
            ),
            quit_item=MenuItemViewModel(text=QUIT_TEXT, enabled=True),
        )
        self._view.render(model)

    def _fix_clipboard_text(self) -> str:
        if self._clipboard_hotkey is None:
            return FIX_CLIPBOARD_TEXT
        formatted = self._clipboard_hotkey.format_for_layout(self._hotkey_binding.display_layout)
        return f"{FIX_CLIPBOARD_TEXT}{SHORTCUT_SEPARATOR}{formatted}"

    def _hotkey_status_text(self) -> str:
        if not self._hotkey_binding.supported:
            return HOTKEY_UNAVAILABLE_TEXT
        if self._active_hotkey is None:
            return HOTKEY_NOT_SET_TEXT
        formatted = self._active_hotkey.format_for_layout(self._hotkey_binding.display_layout)
        return f"{HOTKEY_LABEL_PREFIX}: {formatted}"
