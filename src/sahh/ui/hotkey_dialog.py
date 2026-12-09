"""Reusable Qt hotkey-recorder widget and standalone dialog."""

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from sahh.core.hotkey import BACKQUOTE_KEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout
from sahh.ui.presenters.hotkey_recorder import (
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
DIALOG_MIN_WIDTH = 320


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


class QtHotkeyRecorderWidget(QWidget):
    """Reusable focusable widget capturing shortcuts through ``HotkeyRecorderPresenter``."""

    def __init__(
        self,
        initial_hotkey: Hotkey | None = None,
        display_layout: KeyboardLayout | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the recorder widget and bind its presenter."""
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("Hotkey recorder")

        self._shortcut_label = QLabel(self)
        self._shortcut_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label = QLabel(self)
        self._status_label.setWordWrap(True)
        self._on_validity_changed: Callable[[bool], None] | None = None
        self._on_escape: Callable[[], None] | None = None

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

    def set_validity_listener(self, listener: Callable[[bool], None]) -> None:
        """Notify ``listener`` whenever ``can_save`` changes."""
        self._on_validity_changed = listener

    def set_escape_listener(self, listener: Callable[[], None]) -> None:
        """Notify ``listener`` when bare ``Esc`` is pressed."""
        self._on_escape = listener

    def apply_view_model(self, model: HotkeyRecorderViewModel) -> None:
        """Render ``model`` onto the preview and status labels."""
        self._shortcut_label.setText(model.hotkey_text)
        self._status_label.setText(model.status_text)
        if self._on_validity_changed is not None:
            self._on_validity_changed(model.can_save)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        """Capture the pressed key combination."""
        if (
            int(event.key()) == int(Qt.Key.Key_Escape)
            and event.modifiers() == Qt.KeyboardModifier.NoModifier
            and self._on_escape is not None
        ):
            event.accept()
            self._on_escape()
            return
        modifiers, key, modifier_only = translate_qt_key_event(event)
        self._presenter.record_stroke(modifiers, key, modifier_only=modifier_only)
        event.accept()


class QtHotkeyDialog(QDialog):
    """Modal dialog hosting ``QtHotkeyRecorderWidget`` for the tray's Change hotkey action."""

    def __init__(
        self,
        initial_hotkey: Hotkey | None = None,
        display_layout: KeyboardLayout | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Build the dialog."""
        super().__init__(parent)
        self.setWindowTitle("Change wrong-layout hotkey")
        self.setMinimumWidth(DIALOG_MIN_WIDTH)

        self._chosen: Hotkey | None = None
        self._save_button = QPushButton("Save", self)
        self._cancel_button = QPushButton("Cancel", self)
        self._recorder = QtHotkeyRecorderWidget(
            initial_hotkey=initial_hotkey,
            display_layout=display_layout,
            parent=self,
        )
        self._save_button.setEnabled(self._recorder.recorded_hotkey is not None)
        self._recorder.set_validity_listener(self._save_button.setEnabled)
        self._recorder.set_escape_listener(self.reject)

        self._save_button.clicked.connect(self._confirm)
        self._cancel_button.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        buttons.addWidget(self._cancel_button)
        buttons.addWidget(self._save_button)

        root = QVBoxLayout(self)
        root.addWidget(self._recorder)
        root.addLayout(buttons)
        self._recorder.setFocus()

    @property
    def recorder(self) -> QtHotkeyRecorderWidget:
        """Embedded reusable hotkey-recorder widget."""
        return self._recorder

    @property
    def save_button(self) -> QPushButton:
        """Save confirmation button."""
        return self._save_button

    def chosen_hotkey(self) -> Hotkey | None:
        """Return the confirmed ``Hotkey``, or ``None`` if cancelled."""
        return self._chosen

    def _confirm(self) -> None:
        if self._recorder.recorded_hotkey is not None:
            self._chosen = self._recorder.recorded_hotkey
            self.accept()
