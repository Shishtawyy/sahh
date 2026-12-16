from dataclasses import dataclass, field

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from sahh.core.hotkey import DEFAULT_CLIPBOARD_REPAIR_HOTKEY, Hotkey, Modifier
from sahh.core.policy import ClipboardMode
from sahh.core.settings import AppSettings
from sahh.ui.clipboard_settings_section import QtClipboardRepairSection
from sahh.ui.presenters.clipboard_settings import ClipboardRepairSectionPresenter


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
    active: Hotkey | None = DEFAULT_CLIPBOARD_REPAIR_HOTKEY

    @property
    def active_hotkey(self) -> Hotkey | None:
        return self.active

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        self.active = new_hotkey
        return None


@pytest.fixture
def section(qtbot: QtBot) -> tuple[QtClipboardRepairSection, _Store]:
    view = QtClipboardRepairSection()
    qtbot.addWidget(view)
    store = _Store(AppSettings(clipboard_ask_threshold=0.65))
    presenter = ClipboardRepairSectionPresenter(view, store, _Rebinder())
    view.bind_presenter(presenter)
    presenter.load()
    return view, store


def test_the_section_renders_the_saved_settings(
    section: tuple[QtClipboardRepairSection, _Store],
) -> None:
    view, _ = section
    assert view.title() == "Clipboard repair"
    assert [view.mode_combo.itemText(index) for index in range(view.mode_combo.count())] == [
        "Off",
        "Ask first",
        "Auto-fix",
    ]
    assert view.mode_combo.currentData() == ClipboardMode.ASK_FIRST.value
    assert view.ask_threshold_spin.value() == 65
    assert view.auto_fix_threshold_spin.value() == 85
    assert view.ask_threshold_spin.suffix() == "%"
    assert (view.ask_threshold_spin.minimum(), view.ask_threshold_spin.maximum()) == (1, 100)
    assert view.recorder.recorded_hotkey == DEFAULT_CLIPBOARD_REPAIR_HOTKEY


def test_every_control_has_an_accessible_name(
    section: tuple[QtClipboardRepairSection, _Store],
) -> None:
    view, _ = section
    for widget in (
        view,
        view.mode_combo,
        view.ask_threshold_spin,
        view.auto_fix_threshold_spin,
        view.recorder,
    ):
        assert widget.accessibleName()


def test_choosing_a_mode_saves_it(section: tuple[QtClipboardRepairSection, _Store]) -> None:
    view, store = section
    view.mode_combo.setCurrentIndex(view.mode_combo.findData(ClipboardMode.AUTO_FIX.value))
    assert store.settings.clipboard_mode is ClipboardMode.AUTO_FIX


def test_changing_the_thresholds_saves_them(
    section: tuple[QtClipboardRepairSection, _Store],
) -> None:
    view, store = section
    view.ask_threshold_spin.setValue(70)
    view.auto_fix_threshold_spin.setValue(95)
    assert store.settings.clipboard_ask_threshold == 0.7
    assert store.settings.clipboard_auto_fix_threshold == 0.95


def test_rendering_the_section_saves_nothing(
    section: tuple[QtClipboardRepairSection, _Store],
) -> None:
    _, store = section
    assert store.saved == []


def test_recording_a_hotkey_applies_it(section: tuple[QtClipboardRepairSection, _Store]) -> None:
    view, _ = section
    QTest.keyClick(
        view.recorder,
        Qt.Key.Key_F9,
        Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
    )
    assert view.recorder.recorded_hotkey == Hotkey(Modifier.CTRL | Modifier.SHIFT, "F9")
