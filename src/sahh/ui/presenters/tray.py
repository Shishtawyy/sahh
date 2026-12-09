"""Tray view model and presenter, independent of Qt."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from sahh.version import format_version_label

logger = logging.getLogger(__name__)

PRODUCT_NAME = "Sahh"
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
    placeholder_item: MenuItemViewModel
    quit_item: MenuItemViewModel


class TrayView(Protocol):
    """Thin view updated by ``TrayPresenter``."""

    def render(self, model: TrayViewModel) -> None:
        """Render ``model`` into the system tray icon and menu."""
        ...


class TrayPresenter:
    """Coordinates system theme updates, menu state and quit requests."""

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

    def start(self) -> None:
        """Render the initial tray state and subscribe to theme changes."""
        self._render_for_theme(self._theme_source.current_theme())
        self._theme_source.subscribe(self._render_for_theme)

    def request_quit(self) -> None:
        """Handle the Quit menu action."""
        logger.info("sahh-tray quit requested by user")
        self._on_quit()

    def _render_for_theme(self, theme: SystemTheme) -> None:
        model = TrayViewModel(
            tooltip=self._header_text,
            icon_variant=icon_for_theme(theme),
            header_item=MenuItemViewModel(text=self._header_text, enabled=False),
            placeholder_item=MenuItemViewModel(text=PLACEHOLDER_TEXT, enabled=False),
            quit_item=MenuItemViewModel(text=QUIT_TEXT, enabled=True),
        )
        self._view.render(model)
