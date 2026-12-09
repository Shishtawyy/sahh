"""Tray view model and presenter, independent of Qt."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.version import format_version_label

logger = logging.getLogger(__name__)

PRODUCT_NAME = "Sahh"
HOTKEY_LABEL_PREFIX = "Wrong-layout fix"
HOTKEY_NOT_SET_TEXT = f"{HOTKEY_LABEL_PREFIX}: not set"
HOTKEY_UNAVAILABLE_TEXT = f"{HOTKEY_LABEL_PREFIX}: unavailable on this platform"
CHANGE_HOTKEY_TEXT = "Change hotkey\u2026"
PLACEHOLDER_TEXT = "Clipboard repair (coming soon)"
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
    change_hotkey_item: MenuItemViewModel
    placeholder_item: MenuItemViewModel
    quit_item: MenuItemViewModel


@dataclass(frozen=True, slots=True)
class TrayHotkeyBinding:
    """Configuration connecting ``TrayPresenter`` to global-hotkey display and rebinding."""

    supported: bool = True
    initial_hotkey: Hotkey | None = None
    display_layout: KeyboardLayout | None = None
    on_change_hotkey: Callable[[], Hotkey | None] | None = None


class TrayView(Protocol):
    """Thin view updated by ``TrayPresenter``."""

    def render(self, model: TrayViewModel) -> None:
        """Render ``model`` into the system tray icon and menu."""
        ...


class TrayPresenter:
    """Coordinates system theme updates, menu state, hotkey rebinding and quit requests."""

    def __init__(
        self,
        view: TrayView,
        theme_source: ThemeSource,
        on_quit: Callable[[], None],
        version_label: str | None = None,
    ) -> None:
        """Create a presenter for the system tray.

        Args:
            view: Target tray view.
            theme_source: Desktop colour-scheme observer.
            on_quit: Callback invoked when the user chooses Quit.
            version_label: Header text override; defaults to ``Sahh <version>``.
        """
        self._view = view
        self._theme_source = theme_source
        self._on_quit = on_quit
        self._header_text = (
            version_label if version_label is not None else format_version_label(PRODUCT_NAME)
        )
        self._hotkey_binding = TrayHotkeyBinding(supported=False)
        self._active_hotkey: Hotkey | None = None
        self._current_theme = SystemTheme.LIGHT

    def configure_hotkey(self, binding: TrayHotkeyBinding) -> None:
        """Attach hotkey status and rebinding hooks before ``start``."""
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

    def request_change_hotkey(self) -> None:
        """Open the hotkey recorder flow and refresh the menu label with the result."""
        if not self._hotkey_binding.supported or self._hotkey_binding.on_change_hotkey is None:
            return
        updated = self._hotkey_binding.on_change_hotkey()
        if updated is not None:
            self._active_hotkey = updated
            self._render_for_theme(self._current_theme)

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
            change_hotkey_item=MenuItemViewModel(
                text=CHANGE_HOTKEY_TEXT,
                enabled=(
                    self._hotkey_binding.supported
                    and self._hotkey_binding.on_change_hotkey is not None
                ),
            ),
            placeholder_item=MenuItemViewModel(text=PLACEHOLDER_TEXT, enabled=False),
            quit_item=MenuItemViewModel(text=QUIT_TEXT, enabled=True),
        )
        self._view.render(model)

    def _hotkey_status_text(self) -> str:
        if not self._hotkey_binding.supported:
            return HOTKEY_UNAVAILABLE_TEXT
        if self._active_hotkey is None:
            return HOTKEY_NOT_SET_TEXT
        formatted = self._active_hotkey.format_for_layout(self._hotkey_binding.display_layout)
        return f"{HOTKEY_LABEL_PREFIX}: {formatted}"
