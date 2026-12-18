from dataclasses import dataclass, field

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from sahh.core.hotkey import DEFAULT_INPUT_BOX_HOTKEY, Hotkey, Modifier
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.ui.input_box_settings_section import QtInputBoxSection
from sahh.ui.presenters.input_box_settings import InputBoxSectionPresenter


@dataclass
class _Store:
    settings: AppSettings = field(default_factory=AppSettings)
    saved: list[AppSettings] = field(default_factory=list)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings
        self.saved.append(settings)


@dataclass
class _Rebinder:
    active: Hotkey | None = DEFAULT_INPUT_BOX_HOTKEY
    taken: set[Hotkey] = field(default_factory=set)

    @property
    def active_hotkey(self) -> Hotkey | None:
        return self.active

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        if new_hotkey in self.taken:
            return f"{new_hotkey} is already in use"
        self.active = new_hotkey
        return None


@pytest.fixture
def section(qtbot: QtBot) -> tuple[QtInputBoxSection, _Store, _Rebinder]:
    view = QtInputBoxSection()
    qtbot.addWidget(view)
    store = _Store(AppSettings(input_box_mode=ShapingMode.SHAPE_AND_REVERSE))
    rebinder = _Rebinder(taken={Hotkey(Modifier.CTRL | Modifier.ALT, "L")})
    presenter = InputBoxSectionPresenter(view, store, rebinder)
    view.bind_presenter(presenter)
    presenter.load()
    return view, store, rebinder


def test_section_renders_saved_settings_without_persisting_on_load(
    section: tuple[QtInputBoxSection, _Store, _Rebinder],
) -> None:
    view, store, _ = section
    assert view.title() == "Input box"
    assert store.saved == []
    assert view.recorder.recorded_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert view.mode_combo.currentData() == ShapingMode.SHAPE_AND_REVERSE.value
    assert [view.mode_combo.itemData(index) for index in range(view.mode_combo.count())] == [
        ShapingMode.SHAPE_AND_REVERSE.value,
        ShapingMode.SHAPE_ONLY.value,
    ]


def test_every_control_has_accessible_name_and_keyboard_focus(
    section: tuple[QtInputBoxSection, _Store, _Rebinder],
) -> None:
    view, _, _ = section
    assert view.accessibleName() == "Input box"
    for control in (view.recorder, view.mode_combo):
        assert control.accessibleName()
        assert control.focusPolicy() & Qt.FocusPolicy.TabFocus
    assert view.error_label.accessibleName()


def test_changing_mode_and_hotkey_applies_immediately_and_shows_conflicts_inline(
    section: tuple[QtInputBoxSection, _Store, _Rebinder],
) -> None:
    view, store, rebinder = section
    view.show()

    view.mode_combo.setCurrentIndex(view.mode_combo.findData(ShapingMode.SHAPE_ONLY.value))
    assert store.settings.input_box_mode is ShapingMode.SHAPE_ONLY

    QTest.keyClick(
        view.recorder,
        Qt.Key.Key_L,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier,
    )
    assert view.error_label.isVisible()
    assert "Ctrl+Alt+L" in view.error_label.text()
    assert rebinder.active == DEFAULT_INPUT_BOX_HOTKEY
    assert view.recorder.recorded_hotkey == DEFAULT_INPUT_BOX_HOTKEY

    QTest.keyClick(
        view.recorder,
        Qt.Key.Key_F10,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    expected = Hotkey(Modifier.CTRL | Modifier.SHIFT, "F10")
    assert not view.error_label.isVisible()
    assert rebinder.active == expected
    assert view.recorder.recorded_hotkey == expected


def test_abandoned_modifier_stroke_restores_active_hotkey_when_focus_leaves_recorder(
    section: tuple[QtInputBoxSection, _Store, _Rebinder],
) -> None:
    view, _, _ = section
    view.show()

    QTest.keyPress(view.recorder, Qt.Key.Key_Shift, Qt.KeyboardModifier.ShiftModifier)
    assert "Shift" in view.recorder.shortcut_label.text()

    focus_out = QFocusEvent(QFocusEvent.Type.FocusOut, Qt.FocusReason.BacktabFocusReason)
    QApplication.sendEvent(view.recorder, focus_out)

    assert view.recorder.shortcut_label.text() == str(DEFAULT_INPUT_BOX_HOTKEY)
    assert view.recorder.recorded_hotkey == DEFAULT_INPUT_BOX_HOTKEY

    view.recorder.setFocus()
    QTest.keyClick(
        view.recorder,
        Qt.Key.Key_Tab,
        Qt.KeyboardModifier.ShiftModifier,
    )
    assert view.recorder.shortcut_label.text() == str(DEFAULT_INPUT_BOX_HOTKEY)
