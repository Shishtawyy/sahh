"""Qt-free presenter and view model for the Input box settings section."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.ports import SettingsStore
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.ui.presenters.settings import HOTKEY_UNAVAILABLE_ERROR, HotkeyRebinder

INPUT_BOX_SECTION_TITLE = "Input box"
INPUT_BOX_HOTKEY_LABEL = "Input box hotkey"
SHAPING_MODE_LABEL = "Output mode"
SHAPING_MODE_TEXTS: dict[ShapingMode, str] = {
    ShapingMode.SHAPE_AND_REVERSE: "Shape and reverse (visual order)",
    ShapingMode.SHAPE_ONLY: "Shape only (logical order)",
}


@dataclass(frozen=True, slots=True)
class InputBoxSectionViewModel:
    """Presentation state of the Input box settings section."""

    title: str
    hotkey_label: str
    active_hotkey: Hotkey | None
    hotkey_enabled: bool
    hotkey_error: str
    mode_label: str
    modes: tuple[tuple[ShapingMode, str], ...]
    selected_mode: ShapingMode


class InputBoxSectionView(Protocol):
    """Thin view for the Input box settings section."""

    def render_section(self, model: InputBoxSectionViewModel) -> None:
        """Render ``model`` into the section's widgets."""
        ...


class InputBoxSectionPresenter:
    """Applies the input-box hotkey and shaping mode immediately."""

    def __init__(
        self,
        view: InputBoxSectionView,
        settings_store: SettingsStore,
        hotkey_rebinder: HotkeyRebinder | None = None,
        display_layout: KeyboardLayout | None = None,
        on_hotkey_changed: Callable[[Hotkey | None], None] | None = None,
    ) -> None:
        """Create a presenter for the Input box section."""
        self._view = view
        self._settings_store = settings_store
        self._hotkey_rebinder = hotkey_rebinder
        self._display_layout = display_layout
        self._on_hotkey_changed = on_hotkey_changed
        self._hotkey_error = ""

    def load(self) -> None:
        """Read current settings and the active hotkey and render the section."""
        self._hotkey_error = HOTKEY_UNAVAILABLE_ERROR if self._hotkey_rebinder is None else ""
        self._render()

    def set_mode(self, mode: ShapingMode) -> None:
        """Save ``mode`` immediately."""
        self._save(replace(self._settings_store.load(), input_box_mode=mode))

    def apply_hotkey(self, new_hotkey: Hotkey) -> bool:
        """Register and save ``new_hotkey``, or show the conflict and keep the previous one."""
        if self._hotkey_rebinder is None:
            return False
        reason = self._hotkey_rebinder.try_change_hotkey(new_hotkey)
        if reason is not None:
            formatted = new_hotkey.format_for_layout(self._display_layout)
            self._hotkey_error = f"Could not register {formatted}: {reason}"
            self._render()
            return False
        self._hotkey_error = ""
        if self._on_hotkey_changed is not None:
            self._on_hotkey_changed(self._hotkey_rebinder.active_hotkey)
        self._render()
        return True

    def restore_active_hotkey(self) -> None:
        """Re-render so an abandoned key stroke reverts to the active hotkey."""
        self._render()

    def _save(self, settings: AppSettings) -> None:
        self._settings_store.save(settings)
        self._render()

    def _render(self) -> None:
        settings = self._settings_store.load()
        active_hotkey = (
            self._hotkey_rebinder.active_hotkey if self._hotkey_rebinder is not None else None
        )
        self._view.render_section(
            InputBoxSectionViewModel(
                title=INPUT_BOX_SECTION_TITLE,
                hotkey_label=INPUT_BOX_HOTKEY_LABEL,
                active_hotkey=active_hotkey,
                hotkey_enabled=self._hotkey_rebinder is not None,
                hotkey_error=self._hotkey_error,
                mode_label=SHAPING_MODE_LABEL,
                modes=tuple(SHAPING_MODE_TEXTS.items()),
                selected_mode=settings.input_box_mode,
            )
        )
