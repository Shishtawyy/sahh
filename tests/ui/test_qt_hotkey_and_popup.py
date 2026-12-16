from PySide6.QtCore import QByteArray, QEvent, QPoint, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.ui.hotkey_recorder import QtHotkeyRecorderWidget, translate_qt_key_event
from sahh.ui.qt import QtNativeHotkeyFilter
from sahh.ui.target_popup import QtTargetPopup

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "\u0630"})
FRENCH_LAYOUT = KeyboardLayout("fr", {"en": "French"}, {KeyStroke("D01", 1): "a"})


def test_native_hotkey_filter_dispatches_windows_msg_addresses(qapp: QApplication) -> None:
    _ = qapp
    seen_addresses: list[int] = []

    def handle_address(address: int) -> bool:
        seen_addresses.append(address)
        return address == 0x1234

    event_filter = QtNativeHotkeyFilter(handle_address)
    assert event_filter.nativeEventFilter(QByteArray(b"other_event"), 0x1234) == (False, 0)
    assert event_filter.nativeEventFilter(QByteArray(b"windows_generic_MSG"), 0x1234) == (True, 0)
    assert event_filter.nativeEventFilter(QByteArray(b"windows_generic_MSG"), 0x9999) == (False, 0)
    assert seen_addresses == [0x1234, 0x9999]


def test_hotkey_recorder_widget_records_valid_shortcuts_and_translates_arabic_virtual_keys(
    qapp: QApplication, qtbot: QtBot
) -> None:
    _ = qapp
    validity_states: list[bool] = []
    recorded_hotkeys: list[Hotkey] = []
    escape_calls = 0

    def record_escape() -> None:
        nonlocal escape_calls
        escape_calls += 1

    recorder = QtHotkeyRecorderWidget(
        initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY,
        display_layout=ARABIC_LAYOUT,
    )
    qtbot.addWidget(recorder)
    recorder.set_validity_listener(validity_states.append)
    recorder.set_hotkey_listener(recorded_hotkeys.append)
    recorder.set_escape_listener(record_escape)
    recorder.show()

    assert recorder.shortcut_label.text() == "Ctrl+\u0630"
    assert recorder.recorded_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY

    # Bare key without modifiers marks validity False without firing hotkey_listener.
    QTest.keyClick(recorder, Qt.Key.Key_K)
    assert validity_states == [False]
    assert recorded_hotkeys == []

    # Valid Ctrl+Alt+K combination emits modifier-down previews then marks validity True.
    QTest.keyClick(
        recorder,
        Qt.Key.Key_K,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
    )
    assert validity_states == [False, False, False, True]
    assert recorded_hotkeys == [Hotkey(Modifier.CTRL | Modifier.ALT, "K")]

    QTest.keyClick(recorder, Qt.Key.Key_Escape)
    assert escape_calls == 1

    # Physical VK_OEM_3 (0xC0) with Arabic letter '\u0630' as Qt key still resolves to Backquote.
    synthetic_arabic_backquote = QKeyEvent(
        QEvent.Type.KeyPress,
        0x0630,
        Qt.KeyboardModifier.ControlModifier,
        0,
        0xC0,
        0,
        "\u0630",
    )
    assert translate_qt_key_event(synthetic_arabic_backquote) == (
        Modifier.CTRL,
        "Backquote",
        False,
    )
    assert recorder.status_label.text() != ""


def test_translate_qt_key_event_covers_digits_function_keys_and_modifiers() -> None:
    modifier_only = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_Shift),
        Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.MetaModifier,
    )
    assert translate_qt_key_event(modifier_only) == (Modifier.SHIFT | Modifier.WIN, None, True)

    alt_ctrl_event = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_7),
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
        0,
        0x37,
        0,
    )
    assert translate_qt_key_event(alt_ctrl_event) == (
        Modifier.CTRL | Modifier.ALT,
        "7",
        False,
    )

    native_fn_event = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_F5),
        Qt.KeyboardModifier.ShiftModifier,
        0,
        0x74,
        0,
    )
    assert translate_qt_key_event(native_fn_event) == (Modifier.SHIFT, "F5", False)

    fn_event = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_F12),
        Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    assert translate_qt_key_event(fn_event) == (Modifier.ALT | Modifier.SHIFT, "F12", False)

    qt_digit_fallback = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_4),
        Qt.KeyboardModifier.ControlModifier,
    )
    assert translate_qt_key_event(qt_digit_fallback) == (Modifier.CTRL, "4", False)

    qt_backquote_fallback = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_QuoteLeft),
        Qt.KeyboardModifier.ControlModifier,
    )
    assert translate_qt_key_event(qt_backquote_fallback) == (Modifier.CTRL, "Backquote", False)

    unsupported_event = QKeyEvent(
        QEvent.Type.KeyPress,
        int(Qt.Key.Key_Tab),
        Qt.KeyboardModifier.ControlModifier,
    )
    assert translate_qt_key_event(unsupported_event) == (Modifier.CTRL, None, False)


def test_target_popup_supports_keyboard_mouse_and_escape(qapp: QApplication, qtbot: QtBot) -> None:
    _ = qapp
    popup = QtTargetPopup((ARABIC_LAYOUT, FRENCH_LAYOUT), anchor=QPoint(100, 100))
    qtbot.addWidget(popup)
    popup.show()

    QTest.keyClick(popup.list_widget, Qt.Key.Key_Down)
    QTest.keyClick(popup.list_widget, Qt.Key.Key_Up)
    QTest.keyClick(popup.list_widget, Qt.Key.Key_Down)
    QTest.keyClick(popup.list_widget, Qt.Key.Key_Tab)
    QTest.keyClick(popup.list_widget, Qt.Key.Key_Return)
    assert popup.chosen_layout() == FRENCH_LAYOUT

    click_popup = QtTargetPopup((ARABIC_LAYOUT, FRENCH_LAYOUT), anchor=QPoint(100, 100))
    qtbot.addWidget(click_popup)
    click_popup.show()
    first_item = click_popup.list_widget.item(0)
    assert first_item is not None
    rect = click_popup.list_widget.visualItemRect(first_item)
    QTest.mouseClick(
        click_popup.list_widget.viewport(),
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        rect.center(),
    )
    assert click_popup.chosen_layout() == ARABIC_LAYOUT

    cancel_popup = QtTargetPopup((ARABIC_LAYOUT, FRENCH_LAYOUT), anchor=QPoint(100, 100))
    qtbot.addWidget(cancel_popup)
    cancel_popup.show()
    QTest.keyClick(cancel_popup.list_widget, Qt.Key.Key_Escape)
    assert cancel_popup.chosen_layout() is None
