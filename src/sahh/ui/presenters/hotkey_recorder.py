"""Qt-free presenter and view model for recording a global hotkey combination."""

from dataclasses import dataclass
from typing import Protocol

from sahh.core.hotkey import SEPARATOR, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout
from sahh.errors import InvalidHotkeyError

UNSET_HOTKEY_TEXT = "Not set"
PROMPT_STATUS = "Press a key combination with Ctrl, Alt, Shift or Win."
HOLDING_MODIFIER_STATUS = "Press a key while holding the modifier."
MISSING_MODIFIER_STATUS = "Include at least one modifier (Ctrl, Alt, Shift or Win)."
UNSUPPORTED_KEY_STATUS = "Unsupported key; use A-Z, 0-9, F1-F24 or Backquote."
READY_STATUS = "Ready to save."

_MODIFIER_LABELS = {member: name.title() for name, member in Modifier.__members__.items()}


@dataclass(frozen=True, slots=True)
class HotkeyRecorderViewModel:
    """Presentation state of a hotkey recorder widget."""

    hotkey_text: str
    status_text: str
    can_save: bool


class HotkeyRecorderView(Protocol):
    """Thin recorder widget updated by ``HotkeyRecorderPresenter``."""

    def apply_view_model(self, model: HotkeyRecorderViewModel) -> None:
        """Update the displayed shortcut preview, status hint and Save availability."""
        ...


class HotkeyRecorderPresenter:
    """Validates captured key combinations with ``Hotkey`` and formats previews."""

    def __init__(
        self,
        view: HotkeyRecorderView,
        initial_hotkey: Hotkey | None = None,
        display_layout: KeyboardLayout | None = None,
    ) -> None:
        """Create a recorder presenter."""
        self._view = view
        self._recorded = initial_hotkey
        self._display_layout = display_layout

    @property
    def recorded_hotkey(self) -> Hotkey | None:
        """Most recent valid hotkey held by the recorder, or ``None`` if invalid/unset."""
        return self._recorded

    def start(self) -> None:
        """Render the initial shortcut and prompt."""
        self.set_hotkey(self._recorded)

    def set_hotkey(self, hotkey: Hotkey | None, status_text: str = PROMPT_STATUS) -> None:
        """Set the active ``hotkey`` and render it with ``status_text``."""
        self._recorded = hotkey
        text = (
            hotkey.format_for_layout(self._display_layout)
            if hotkey is not None
            else UNSET_HOTKEY_TEXT
        )
        self._view.apply_view_model(
            HotkeyRecorderViewModel(
                hotkey_text=text,
                status_text=status_text,
                can_save=hotkey is not None,
            )
        )

    def record_stroke(
        self,
        modifiers: Modifier,
        key: str | None,
        *,
        modifier_only: bool = False,
    ) -> None:
        """Process one captured key-press combination."""
        if modifier_only:
            prefix = _format_modifiers(modifiers)
            preview = f"{prefix}{SEPARATOR}\u2026" if prefix else UNSET_HOTKEY_TEXT
            self._view.apply_view_model(
                HotkeyRecorderViewModel(
                    hotkey_text=preview,
                    status_text=HOLDING_MODIFIER_STATUS,
                    can_save=self._recorded is not None,
                )
            )
            return

        if key is None:
            self._recorded = None
            self._view.apply_view_model(
                HotkeyRecorderViewModel(
                    hotkey_text=UNSET_HOTKEY_TEXT,
                    status_text=UNSUPPORTED_KEY_STATUS,
                    can_save=False,
                )
            )
            return

        try:
            hotkey = Hotkey(modifiers, key)
        except InvalidHotkeyError:
            self._recorded = None
            self._view.apply_view_model(
                HotkeyRecorderViewModel(
                    hotkey_text=key,
                    status_text=MISSING_MODIFIER_STATUS,
                    can_save=False,
                )
            )
            return

        self._recorded = hotkey
        self._view.apply_view_model(
            HotkeyRecorderViewModel(
                hotkey_text=hotkey.format_for_layout(self._display_layout),
                status_text=READY_STATUS,
                can_save=True,
            )
        )


def _format_modifiers(modifiers: Modifier) -> str:
    return SEPARATOR.join(_MODIFIER_LABELS[member] for member in Modifier if member in modifiers)
