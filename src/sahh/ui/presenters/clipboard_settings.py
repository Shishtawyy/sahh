"""Qt-free presenter and view model for the Clipboard repair settings section."""

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Protocol

from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.policy import ClipboardMode
from sahh.core.ports import SettingsStore
from sahh.core.settings import AppSettings
from sahh.ui.presenters.settings import HOTKEY_UNAVAILABLE_ERROR, HotkeyRebinder

CLIPBOARD_REPAIR_SECTION_TITLE = "Clipboard repair"
MODE_LABEL = "When copied text looks broken"
ASK_THRESHOLD_LABEL = "Ask first from confidence"
AUTO_FIX_THRESHOLD_LABEL = "Auto-fix from confidence"
CLIPBOARD_HOTKEY_LABEL = "Fix clipboard hotkey"
MODE_TEXTS: dict[ClipboardMode, str] = {
    ClipboardMode.OFF: "Off",
    ClipboardMode.ASK_FIRST: "Ask first",
    ClipboardMode.AUTO_FIX: "Auto-fix",
}
# A threshold of zero would offer a fix for every copy, including text with no evidence at all.
MIN_THRESHOLD_PERCENT = 1
MAX_THRESHOLD_PERCENT = 100


@dataclass(frozen=True, slots=True)
class ClipboardRepairSectionViewModel:
    """Presentation state of the Clipboard repair settings section."""

    title: str
    mode_label: str
    modes: tuple[tuple[ClipboardMode, str], ...]
    selected_mode: ClipboardMode
    ask_threshold_label: str
    ask_threshold_percent: int
    auto_fix_threshold_label: str
    auto_fix_threshold_percent: int
    hotkey_label: str
    active_hotkey: Hotkey | None
    hotkey_enabled: bool
    hotkey_error: str


class ClipboardRepairSectionView(Protocol):
    """Thin view for the Clipboard repair settings section."""

    def render_section(self, model: ClipboardRepairSectionViewModel) -> None:
        """Render ``model`` into the section's widgets."""
        ...


def _percent(threshold: float) -> int:
    return round(threshold * MAX_THRESHOLD_PERCENT)


def _threshold(percent: int) -> float:
    clamped = min(max(percent, MIN_THRESHOLD_PERCENT), MAX_THRESHOLD_PERCENT)
    return clamped / MAX_THRESHOLD_PERCENT


class ClipboardRepairSectionPresenter:
    """Applies the clipboard mode, thresholds and hotkey immediately."""

    def __init__(
        self,
        view: ClipboardRepairSectionView,
        settings_store: SettingsStore,
        hotkey_rebinder: HotkeyRebinder | None = None,
        display_layout: KeyboardLayout | None = None,
        on_hotkey_changed: Callable[[Hotkey | None], None] | None = None,
    ) -> None:
        """Create a presenter for the Clipboard repair section."""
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

    def set_mode(self, mode: ClipboardMode) -> None:
        """Save ``mode``."""
        self._save(replace(self._settings_store.load(), clipboard_mode=mode))

    def set_ask_threshold_percent(self, percent: int) -> None:
        """Save the Ask first threshold, given in percent and kept within 1 to 100."""
        self._save(
            replace(self._settings_store.load(), clipboard_ask_threshold=_threshold(percent))
        )

    def set_auto_fix_threshold_percent(self, percent: int) -> None:
        """Save the Auto-fix threshold, given in percent and kept within 1 to 100."""
        self._save(
            replace(self._settings_store.load(), clipboard_auto_fix_threshold=_threshold(percent))
        )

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
            ClipboardRepairSectionViewModel(
                title=CLIPBOARD_REPAIR_SECTION_TITLE,
                mode_label=MODE_LABEL,
                modes=tuple(MODE_TEXTS.items()),
                selected_mode=settings.clipboard_mode,
                ask_threshold_label=ASK_THRESHOLD_LABEL,
                ask_threshold_percent=_percent(settings.clipboard_ask_threshold),
                auto_fix_threshold_label=AUTO_FIX_THRESHOLD_LABEL,
                auto_fix_threshold_percent=_percent(settings.clipboard_auto_fix_threshold),
                hotkey_label=CLIPBOARD_HOTKEY_LABEL,
                active_hotkey=active_hotkey,
                hotkey_enabled=self._hotkey_rebinder is not None,
                hotkey_error=self._hotkey_error,
            )
        )
