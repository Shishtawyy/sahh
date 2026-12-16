"""Reusable Qt hotkey-recorder widget and physical virtual-key translation."""

from collections.abc import Callable

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFocusEvent, QKeyEvent
from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout, QWidget

from sahh.core.hotkey import BACKQUOTE_KEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout
from sahh.ui.presenters.hotkey_recorder import (
    PROMPT_STATUS,
    HotkeyRecorderPresenter,
    HotkeyRecorderViewModel,
)

VK_0 = 0x30
VK_9 = 0x39
VK_A = 0x41
VK_Z = 0x5A
VK_F1 = 0x70
VK_F24 = 0x87
VK_OEM_3 = 0xC0
VK_MODIFIER_MAP: dict[int, Modifier] = {
    0x10: Modifier.SHIFT,
    0x11: Modifier.CTRL,
    0x12: Modifier.ALT,
    0x5B: Modifier.WIN,
    0x5C: Modifier.WIN,
    0xA0: Modifier.SHIFT,
    0xA1: Modifier.SHIFT,
    0xA2: Modifier.CTRL,
    0xA3: Modifier.CTRL,
    0xA4: Modifier.ALT,
    0xA5: Modifier.ALT,
}
QT_MODIFIER_MAP: dict[int, Modifier] = {
    int(Qt.Key.Key_Control): Modifier.CTRL,
    int(Qt.Key.Key_Alt): Modifier.ALT,
    int(Qt.Key.Key_AltGr): Modifier.ALT,
    int(Qt.Key.Key_Shift): Modifier.SHIFT,
    int(Qt.Key.Key_Meta): Modifier.WIN,
}
QT_BACKQUOTE_KEYS = frozenset({int(Qt.Key.Key_QuoteLeft), int(Qt.Key.Key_AsciiTilde)})
DEFAULT_ACCESSIBLE_NAME = "Hotkey recorder"


def translate_qt_key_event(event: QKeyEvent) -> tuple[Modifier, str | None, bool]:
    """Extract ``(modifiers, canonical_key, modifier_only)`` from ``event``."""
    modifiers = _extract_modifiers(event.modifiers())
    native_vk = int(event.nativeVirtualKey())
    qt_key = int(event.key())

    pressed_modifier = VK_MODIFIER_MAP.get(native_vk) or QT_MODIFIER_MAP.get(qt_key)
    if pressed_modifier is not None:
        return modifiers | pressed_modifier, None, True

    # Prefer the physical Win32 virtual-key code when present so shortcuts record the same
    # physical key even while an Arabic keyboard layout is active.
    from_native = _key_from_native_vk(native_vk)
    if from_native is not None:
        return modifiers, from_native, False
    return modifiers, _key_from_qt_key(qt_key), False


def _extract_modifiers(qt_modifiers: Qt.KeyboardModifier) -> Modifier:
    result = Modifier(0)
    if qt_modifiers & Qt.KeyboardModifier.ControlModifier:
        result |= Modifier.CTRL
    if qt_modifiers & Qt.KeyboardModifier.AltModifier:
        result |= Modifier.ALT
    if qt_modifiers & Qt.KeyboardModifier.ShiftModifier:
        result |= Modifier.SHIFT
    if qt_modifiers & Qt.KeyboardModifier.MetaModifier:
        result |= Modifier.WIN
    return result


def _key_from_native_vk(virtual_key: int) -> str | None:
    if virtual_key == VK_OEM_3:
        return BACKQUOTE_KEY
    if VK_A <= virtual_key <= VK_Z or VK_0 <= virtual_key <= VK_9:
        return chr(virtual_key)
    if VK_F1 <= virtual_key <= VK_F24:
        return f"F{virtual_key - VK_F1 + 1}"
    return None


def _key_from_qt_key(qt_key: int) -> str | None:
    if qt_key in QT_BACKQUOTE_KEYS:
        return BACKQUOTE_KEY
    if int(Qt.Key.Key_A) <= qt_key <= int(Qt.Key.Key_Z):
        return chr(qt_key)
    if int(Qt.Key.Key_0) <= qt_key <= int(Qt.Key.Key_9):
        return chr(qt_key)
    if int(Qt.Key.Key_F1) <= qt_key <= int(Qt.Key.Key_F24):
        return f"F{qt_key - int(Qt.Key.Key_F1) + 1}"
    return None


def _is_focus_traversal_key(event: QKeyEvent) -> bool:
    key = int(event.key())
    modifiers = event.modifiers()
    if key == int(Qt.Key.Key_Backtab) and modifiers in (
        Qt.KeyboardModifier.NoModifier,
        Qt.KeyboardModifier.ShiftModifier,
    ):
        return True
    return key == int(Qt.Key.Key_Tab) and modifiers in (
        Qt.KeyboardModifier.NoModifier,
        Qt.KeyboardModifier.ShiftModifier,
    )


class QtHotkeyRecorderWidget(QFrame):
    """Reusable focusable widget capturing shortcuts through ``HotkeyRecorderPresenter``."""

    def __init__(
        self,
        initial_hotkey: Hotkey | None = None,
        display_layout: KeyboardLayout | None = None,
        accessible_name: str = DEFAULT_ACCESSIBLE_NAME,
        parent: QWidget | None = None,
    ) -> None:
        """Build the recorder widget and bind its presenter."""
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(accessible_name)
        self.setAccessibleDescription(PROMPT_STATUS)

        self._shortcut_label = QLabel(self)
        self._shortcut_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label = QLabel(self)
        self._status_label.setWordWrap(True)
        self._on_validity_changed: Callable[[bool], None] | None = None
        self._on_hotkey_recorded: Callable[[Hotkey], None] | None = None
        self._on_escape: Callable[[], None] | None = None
        self._on_focus_lost: Callable[[], None] | None = None

        layout = QVBoxLayout(self)
        layout.addWidget(self._shortcut_label)
        layout.addWidget(self._status_label)

        self._presenter = HotkeyRecorderPresenter(
            view=self,
            initial_hotkey=initial_hotkey,
            display_layout=display_layout,
        )
        self._presenter.start()

    @property
    def shortcut_label(self) -> QLabel:
        """Label displaying the formatted key combination."""
        return self._shortcut_label

    @property
    def status_label(self) -> QLabel:
        """Label displaying validation instructions or errors."""
        return self._status_label

    @property
    def recorded_hotkey(self) -> Hotkey | None:
        """Currently valid recorded ``Hotkey``, or ``None``."""
        return self._presenter.recorded_hotkey

    def set_hotkey(self, hotkey: Hotkey | None, status_text: str = PROMPT_STATUS) -> None:
        """Display ``hotkey`` and ``status_text`` without firing the recorded callback."""
        self._presenter.set_hotkey(hotkey, status_text=status_text)

    def set_validity_listener(self, listener: Callable[[bool], None]) -> None:
        """Notify ``listener`` whenever ``can_save`` changes."""
        self._on_validity_changed = listener

    def set_hotkey_listener(self, listener: Callable[[Hotkey], None]) -> None:
        """Notify ``listener`` whenever the user completes a valid shortcut."""
        self._on_hotkey_recorded = listener

    def set_escape_listener(self, listener: Callable[[], None]) -> None:
        """Notify ``listener`` when bare ``Esc`` is pressed."""
        self._on_escape = listener

    def set_focus_lost_listener(self, listener: Callable[[], None]) -> None:
        """Notify ``listener`` when keyboard focus leaves the recorder."""
        self._on_focus_lost = listener

    def apply_view_model(self, model: HotkeyRecorderViewModel) -> None:
        """Render ``model`` onto the preview and status labels."""
        self._shortcut_label.setText(model.hotkey_text)
        self._status_label.setText(model.status_text)
        if self._on_validity_changed is not None:
            self._on_validity_changed(model.can_save)

    def event(self, event: QEvent) -> bool:
        """Preserve Tab focus traversal and notify when tabbing out of an incomplete edit."""
        is_tab = (
            event.type() == QEvent.Type.KeyPress
            and isinstance(event, QKeyEvent)
            and _is_focus_traversal_key(event)
        )
        handled = super().event(event)
        if is_tab and self._on_focus_lost is not None:
            self._on_focus_lost()
        return handled

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802
        """Notify listeners when focus leaves the recorder."""
        super().focusOutEvent(event)
        if self._on_focus_lost is not None:
            self._on_focus_lost()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Capture the pressed key combination."""
        if (
            int(event.key()) == int(Qt.Key.Key_Escape)
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
        ):
            if self._on_escape is not None:
                event.accept()
                self._on_escape()
            else:
                event.ignore()
            return
        if _is_focus_traversal_key(event):
            event.ignore()
            return
        modifiers, key, modifier_only = translate_qt_key_event(event)
        self._presenter.record_stroke(modifiers, key, modifier_only=modifier_only)
        event.accept()
        recorded = self._presenter.recorded_hotkey
        if not modifier_only and recorded is not None and self._on_hotkey_recorded is not None:
            self._on_hotkey_recorded(recorded)
