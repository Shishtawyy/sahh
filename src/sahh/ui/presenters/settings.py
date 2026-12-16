"""Qt-free presenters and view models for the section-based Settings window."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Protocol

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.ports import SettingsStore

SETTINGS_WINDOW_TITLE = "Sahh Settings"
CLOSE_SETTINGS_TEXT = "Close"
WRONG_LAYOUT_SECTION_TITLE = "Wrong-layout fix"
WRONG_LAYOUT_HOTKEY_LABEL = "Wrong-layout hotkey"
SWITCH_LAYOUT_LABEL = "Switch keyboard layout after conversion"
HOTKEY_UNAVAILABLE_ERROR = "Global hotkeys are unavailable on this platform."


class HotkeyRebinder(Protocol):
    """Reads and live-rebinds the wrong-layout global hotkey."""

    @property
    def active_hotkey(self) -> Hotkey | None:
        """Currently registered global hotkey, or ``None`` if none is active."""
        ...

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        """Register and persist ``new_hotkey``; return an error detail on conflict."""
        ...


class SettingsSectionController(Protocol):
    """Independent section controller hosted inside ``SettingsWindowPresenter``."""

    def load(self) -> None:
        """Load persisted settings and render the section's controls."""
        ...


class SettingsWindowView(Protocol):
    """Top-level settings window capable of showing and focusing a single instance."""

    def is_open(self) -> bool:
        """Return whether the settings window is currently open."""
        ...

    def present(self) -> None:
        """Show the window if hidden and bring it to the front."""
        ...


class SettingsWindowPresenter:
    """Opens the single settings window and loads all registered sections when closed."""

    def __init__(
        self,
        window: SettingsWindowView,
        sections: Sequence[SettingsSectionController],
    ) -> None:
        """Create a presenter managing ``window`` and its modular ``sections``."""
        self._window = window
        self._sections = tuple(sections)

    def open(self) -> None:
        """Load sections when opening a closed window, then bring the window to the front."""
        if not self._window.is_open():
            for section in self._sections:
                section.load()
        self._window.present()


@dataclass(frozen=True, slots=True)
class WrongLayoutSectionViewModel:
    """Presentation state of the Wrong-layout fix settings section."""

    title: str
    hotkey_label: str
    active_hotkey: Hotkey | None
    hotkey_enabled: bool
    hotkey_error: str
    switch_layout_label: str
    switch_layout_checked: bool


class WrongLayoutSectionView(Protocol):
    """Thin view for the Wrong-layout fix settings section."""

    def render_section(self, model: WrongLayoutSectionViewModel) -> None:
        """Render ``model`` into the section's widgets."""
        ...


class WrongLayoutSectionPresenter:
    """Applies wrong-layout hotkey and layout-switch preferences immediately."""

    def __init__(
        self,
        view: WrongLayoutSectionView,
        settings_store: SettingsStore,
        hotkey_rebinder: HotkeyRebinder | None = None,
        display_layout: KeyboardLayout | None = None,
        on_hotkey_changed: Callable[[Hotkey | None], None] | None = None,
    ) -> None:
        """Create a presenter for the Wrong-layout fix section."""
        self._view = view
        self._settings_store = settings_store
        self._hotkey_rebinder = hotkey_rebinder
        self._display_layout = display_layout
        self._on_hotkey_changed = on_hotkey_changed
        self._hotkey_error = ""

    def load(self) -> None:
        """Read current settings and active hotkey and render the section."""
        self._hotkey_error = HOTKEY_UNAVAILABLE_ERROR if self._hotkey_rebinder is None else ""
        self._render()

    def apply_hotkey(self, new_hotkey: Hotkey) -> bool:
        """Register and save ``new_hotkey``, or show the conflict and keep the previous hotkey."""
        if self._hotkey_rebinder is None:
            return False
        reason = self._hotkey_rebinder.try_change_hotkey(new_hotkey)
        if reason is not None:
            formatted = new_hotkey.format_for_layout(self._display_layout)
            self._hotkey_error = f"Could not register {formatted}: {reason}"
            self._render()
            return False
        self._hotkey_error = ""
        active = self._hotkey_rebinder.active_hotkey
        if self._on_hotkey_changed is not None:
            self._on_hotkey_changed(active)
        self._render()
        return True

    def set_switch_layout_after_conversion(self, *, enabled: bool) -> None:
        """Persist ``switch_layout_after_conversion`` immediately without altering other keys."""
        updated = replace(self._settings_store.load(), switch_layout_after_conversion=enabled)
        self._settings_store.save(updated)
        self._render()

    def restore_active_hotkey(self) -> None:
        """Re-render the section so an abandoned invalid key stroke reverts to the active hotkey."""
        self._render()

    def _render(self) -> None:
        settings = self._settings_store.load()
        active_hotkey = (
            self._hotkey_rebinder.active_hotkey if self._hotkey_rebinder is not None else None
        )
        self._view.render_section(
            WrongLayoutSectionViewModel(
                title=WRONG_LAYOUT_SECTION_TITLE,
                hotkey_label=WRONG_LAYOUT_HOTKEY_LABEL,
                active_hotkey=active_hotkey,
                hotkey_enabled=self._hotkey_rebinder is not None,
                hotkey_error=self._hotkey_error,
                switch_layout_label=SWITCH_LAYOUT_LABEL,
                switch_layout_checked=settings.switch_layout_after_conversion,
            )
        )
