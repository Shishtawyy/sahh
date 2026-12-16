from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QGroupBox, QWidget
from pytestqt.qtbot import QtBot

from sahh.adapters.settings import TomlSettingsStore
from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.settings import AppSettings
from sahh.errors import HotkeyRegistrationError
from sahh.ui.presenters.hotkey_recorder import PROMPT_STATUS
from sahh.ui.presenters.settings import (
    SettingsWindowPresenter,
    WrongLayoutSectionPresenter,
)
from sahh.ui.settings_window import QtSettingsWindow, QtWrongLayoutSection

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "\u0630"})


@dataclass
class _FakeHotkeyBackend:
    taken: set[Hotkey] = field(default_factory=set)
    registered: dict[Hotkey, Callable[[], None]] = field(default_factory=dict)

    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
        if hotkey in self.taken or hotkey in self.registered:
            message = f"{hotkey} is taken"
            raise HotkeyRegistrationError(message)
        self.registered[hotkey] = callback

    def unregister(self, hotkey: Hotkey) -> None:
        self.registered.pop(hotkey, None)


def _tab_focus_chain(root: QWidget) -> list[QWidget]:
    ordered: list[QWidget] = []
    seen: set[QWidget] = set()
    cursor: QWidget | None = root
    while cursor is not None and cursor not in seen:
        seen.add(cursor)
        if cursor is not root and bool(cursor.focusPolicy() & Qt.FocusPolicy.TabFocus):
            ordered.append(cursor)
        cursor = cursor.nextInFocusChain()
    return ordered


class _SilentNotifier:
    def notify(self, _title: str, _message: str) -> None:
        return None


def _build_settings_harness(
    tmp_path: Path,
    qtbot: QtBot,
    *,
    taken: set[Hotkey] | None = None,
) -> tuple[
    TomlSettingsStore,
    LayoutHotkeyController,
    QtWrongLayoutSection,
    QtSettingsWindow,
    SettingsWindowPresenter,
    list[Hotkey | None],
]:
    store = TomlSettingsStore(tmp_path / "settings.toml")
    backend = _FakeHotkeyBackend(taken=set(taken or ()))
    controller = LayoutHotkeyController(
        backend=backend,
        settings_store=store,
        notifier=_SilentNotifier(),
        on_triggered=lambda: None,
    )
    controller.start()

    changed_hotkeys: list[Hotkey | None] = []
    section = QtWrongLayoutSection(display_layout=ARABIC_LAYOUT)
    section_presenter = WrongLayoutSectionPresenter(
        view=section,
        settings_store=store,
        hotkey_rebinder=controller,
        display_layout=ARABIC_LAYOUT,
        on_hotkey_changed=changed_hotkeys.append,
    )
    section.bind_presenter(section_presenter)

    window = QtSettingsWindow(sections=(section,))
    qtbot.addWidget(window)
    window_presenter = SettingsWindowPresenter(window=window, sections=(section_presenter,))
    return store, controller, section, window, window_presenter, changed_hotkeys


def test_settings_window_applies_and_persists_hotkey_and_layout_switch_immediately(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    _ = qapp
    taken = Hotkey(Modifier.CTRL | Modifier.ALT, "T")
    store, controller, section, window, window_presenter, changed = _build_settings_harness(
        tmp_path, qtbot, taken={taken}
    )

    window_presenter.open()
    assert window.is_open()
    assert not store.path.exists()
    assert section.recorder.shortcut_label.text() == "Ctrl+\u0630"
    assert section.switch_layout_checkbox.isChecked()
    assert not section.error_label.isVisible()

    # Valid hotkey applies immediately, persists to TOML, and notifies tray observer.
    replacement = Hotkey(Modifier.CTRL | Modifier.ALT, "K")
    QTest.keyClick(
        section.recorder,
        Qt.Key.Key_K,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
    )
    assert controller.active_hotkey == replacement
    assert section.recorder.shortcut_label.text() == "Ctrl+Alt+K"
    assert not section.error_label.isVisible()
    assert changed == [replacement]
    assert store.load() == AppSettings(
        layout_swap_hotkey=replacement,
        switch_layout_after_conversion=True,
    )

    # Failed hotkey registration displays error inside the window and keeps previous hotkey.
    QTest.keyClick(
        section.recorder,
        Qt.Key.Key_T,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
    )
    assert controller.active_hotkey == replacement
    assert section.recorder.shortcut_label.text() == "Ctrl+Alt+K"
    assert section.error_label.isVisible()
    assert "taken" in section.error_label.text()
    assert store.load().layout_swap_hotkey == replacement

    # Toggling the checkbox via keyboard Space persists immediately without losing the hotkey.
    section.switch_layout_checkbox.setFocus()
    QTest.keyClick(section.switch_layout_checkbox, Qt.Key.Key_Space)
    assert not section.switch_layout_checkbox.isChecked()
    assert store.load() == AppSettings(
        layout_swap_hotkey=replacement,
        switch_layout_after_conversion=False,
    )


def test_single_settings_window_focuses_existing_instance_and_reloads_after_close(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    _ = qapp
    store, _controller, section, window, window_presenter, _changed = _build_settings_harness(
        tmp_path, qtbot
    )

    window_presenter.open()
    assert window.is_open()
    window.showMinimized()
    window_presenter.open()
    assert window.is_open()
    assert not (window.windowState() & Qt.WindowState.WindowMinimized)

    # Pressing Escape inside the recorder closes the window instead of recording Escape.
    section.recorder.setFocus()
    QTest.keyClick(section.recorder, Qt.Key.Key_Escape)
    assert not window.is_open()

    # External settings changes load fresh when the closed window is opened again.
    store.save(
        AppSettings(
            layout_swap_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY,
            switch_layout_after_conversion=False,
        )
    )
    window_presenter.open()
    assert window.is_open()
    assert not section.switch_layout_checkbox.isChecked()

    window.close_button.click()
    assert not window.is_open()


def test_controls_have_accessible_names_and_keyboard_tab_navigation_preserves_hotkey(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    _ = qapp
    _store, _controller, section, window, window_presenter, _changed = _build_settings_harness(
        tmp_path, qtbot
    )
    window_presenter.open()
    window.activateWindow()

    # Sections precede the footer Close button in the Tab focus chain.
    assert _tab_focus_chain(window) == [
        section.recorder,
        section.switch_layout_checkbox,
        window.close_button,
    ]

    for control in (
        section,
        section.recorder,
        section.error_label,
        section.switch_layout_checkbox,
        window.close_button,
    ):
        assert control.accessibleName().strip() != ""

    for focusable in (section.recorder, section.switch_layout_checkbox, window.close_button):
        assert bool(focusable.focusPolicy() & Qt.FocusPolicy.TabFocus)

    # Bare key shows hint while focused, and tabbing away restores the active hotkey preview.
    section.recorder.setFocus()
    QTest.keyClick(section.recorder, Qt.Key.Key_K)
    assert "modifier" in section.recorder.status_label.text().lower()

    QTest.keyClick(section.recorder, Qt.Key.Key_Tab)
    assert section.recorder.shortcut_label.text() == "Ctrl+\u0630"
    assert section.recorder.recorded_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY

    # Tab and Shift+Tab directly on the recorder preserve the active shortcut display.
    section.recorder.setFocus()
    QTest.keyClick(section.recorder, Qt.Key.Key_Tab)
    assert section.recorder.shortcut_label.text() == "Ctrl+\u0630"

    section.recorder.setFocus()
    QTest.keyClick(
        section.recorder,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )
    assert section.recorder.shortcut_label.text() == "Ctrl+\u0630"
    assert section.recorder.status_label.text() == PROMPT_STATUS


def test_settings_window_hosts_additional_sections_without_modifying_existing_section(
    qapp: QApplication, qtbot: QtBot, tmp_path: Path
) -> None:
    _ = qapp
    store = TomlSettingsStore(tmp_path / "settings.toml")
    wrong_layout = QtWrongLayoutSection()
    wrong_layout_presenter = WrongLayoutSectionPresenter(
        view=wrong_layout,
        settings_store=store,
        hotkey_rebinder=None,
    )
    wrong_layout.bind_presenter(wrong_layout_presenter)

    extra_loaded = 0

    class _ExtraController:
        def load(self) -> None:
            nonlocal extra_loaded
            extra_loaded += 1

    extra_section = QGroupBox("Clipboard repair")
    extra_section.setAccessibleName("Clipboard repair")
    window = QtSettingsWindow(sections=(wrong_layout, extra_section))
    qtbot.addWidget(window)
    presenter = SettingsWindowPresenter(
        window=window,
        sections=(wrong_layout_presenter, _ExtraController()),
    )

    presenter.open()
    assert window.sections == (wrong_layout, extra_section)
    assert extra_loaded == 1
    assert not wrong_layout.recorder.isEnabled()
    assert wrong_layout.error_label.isVisible()
