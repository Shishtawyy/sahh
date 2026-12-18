from dataclasses import dataclass, field

import pytest
from pytestqt.qtbot import QtBot

from sahh.core.settings import AppSettings
from sahh.core.startup import StartupService
from sahh.ui.general_settings_section import QtGeneralSection
from sahh.ui.presenters.general_settings import GeneralSectionPresenter
from tests.core.fakes import FakeStartupRegistry

COMMAND = r'"C:\Sahh\sahh-tray.exe"'


@dataclass
class _Store:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


def _section(
    qtbot: QtBot, startup: StartupService | None
) -> tuple[QtGeneralSection, _Store, GeneralSectionPresenter]:
    view = QtGeneralSection()
    qtbot.addWidget(view)
    store = _Store()
    presenter = GeneralSectionPresenter(view, store, startup)
    view.bind_presenter(presenter)
    presenter.load()
    return view, store, presenter


@pytest.fixture
def registry() -> FakeStartupRegistry:
    return FakeStartupRegistry()


def test_the_section_shows_the_checked_start_option(
    qtbot: QtBot, registry: FakeStartupRegistry
) -> None:
    view, _, _ = _section(qtbot, StartupService(registry, COMMAND))

    assert view.title() == "General"
    assert view.start_checkbox.text() == "Start Sahh with Windows"
    assert view.start_checkbox.isChecked()
    assert view.start_checkbox.isEnabled()
    assert not view.note_label.isVisibleTo(view)
    assert not view.error_label.isVisibleTo(view)


def test_every_control_has_an_accessible_name(qtbot: QtBot, registry: FakeStartupRegistry) -> None:
    view, _, _ = _section(qtbot, StartupService(registry, COMMAND))

    assert view.accessibleName() == "General"
    assert view.start_checkbox.accessibleName() == "Start Sahh with Windows"


def test_clearing_the_box_saves_the_choice_and_removes_the_entry(
    qtbot: QtBot, registry: FakeStartupRegistry
) -> None:
    registry.stored = COMMAND
    view, store, _ = _section(qtbot, StartupService(registry, COMMAND))

    view.start_checkbox.click()

    assert store.settings.start_with_windows is False
    assert registry.stored is None


def test_rendering_does_not_write_the_entry(qtbot: QtBot, registry: FakeStartupRegistry) -> None:
    _, _, presenter = _section(qtbot, StartupService(registry, COMMAND))

    presenter.load()

    assert registry.writes == []


def test_a_source_run_shows_a_disabled_box_with_its_reason(qtbot: QtBot) -> None:
    view, _, _ = _section(qtbot, StartupService(FakeStartupRegistry(), None))

    assert not view.start_checkbox.isEnabled()
    assert view.note_label.isVisibleTo(view)
    assert "installed application" in view.note_label.text()
