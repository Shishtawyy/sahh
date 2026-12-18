from dataclasses import dataclass, field

import pytest

from sahh.core.settings import AppSettings
from sahh.core.startup import StartupService
from sahh.errors import StartupRegistrationError
from sahh.ui.presenters.general_settings import (
    GENERAL_SECTION_TITLE,
    NOT_PACKAGED_NOTE,
    NOT_SUPPORTED_NOTE,
    START_WITH_WINDOWS_LABEL,
    GeneralSectionPresenter,
    GeneralSectionViewModel,
)
from tests.core.fakes import FakeStartupRegistry

COMMAND = r'"C:\Sahh\sahh-tray.exe"'


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


@dataclass
class FakeSectionView:
    rendered: list[GeneralSectionViewModel] = field(default_factory=list)

    def render_section(self, model: GeneralSectionViewModel) -> None:
        self.rendered.append(model)

    @property
    def latest(self) -> GeneralSectionViewModel:
        return self.rendered[-1]


def _presenter(
    startup: StartupService | None,
    store: FakeSettingsStore | None = None,
) -> tuple[GeneralSectionPresenter, FakeSectionView, FakeSettingsStore]:
    view = FakeSectionView()
    active_store = store if store is not None else FakeSettingsStore()
    return GeneralSectionPresenter(view, active_store, startup), view, active_store


def test_load_shows_the_saved_choice_as_an_editable_checkbox() -> None:
    presenter, view, _ = _presenter(StartupService(FakeStartupRegistry(), COMMAND))

    presenter.load()

    assert view.latest == GeneralSectionViewModel(
        title=GENERAL_SECTION_TITLE,
        start_label=START_WITH_WINDOWS_LABEL,
        start_checked=True,
        start_enabled=True,
        note="",
        error="",
    )


def test_turning_it_off_saves_the_choice_and_removes_the_entry() -> None:
    registry = FakeStartupRegistry(stored=COMMAND)
    presenter, view, store = _presenter(StartupService(registry, COMMAND))

    presenter.set_start_with_windows(enabled=False)

    assert store.settings.start_with_windows is False
    assert registry.stored is None
    assert view.latest.start_checked is False
    assert view.latest.error == ""


def test_turning_it_on_saves_the_choice_and_writes_the_entry() -> None:
    registry = FakeStartupRegistry()
    store = FakeSettingsStore(AppSettings(start_with_windows=False))
    presenter, view, _ = _presenter(StartupService(registry, COMMAND), store)

    presenter.set_start_with_windows(enabled=True)

    assert store.settings.start_with_windows is True
    assert registry.stored == COMMAND
    assert view.latest.start_checked is True


def test_other_settings_survive_the_change() -> None:
    store = FakeSettingsStore(AppSettings(switch_layout_after_conversion=False))
    presenter, _, _ = _presenter(StartupService(FakeStartupRegistry(), COMMAND), store)

    presenter.set_start_with_windows(enabled=False)

    assert store.settings.switch_layout_after_conversion is False


def test_a_failed_entry_change_is_shown_and_the_choice_is_kept() -> None:
    registry = FakeStartupRegistry(error=StartupRegistrationError("access denied"))
    presenter, view, store = _presenter(StartupService(registry, COMMAND))

    presenter.set_start_with_windows(enabled=True)

    assert "access denied" in view.latest.error
    assert store.settings.start_with_windows is True


def test_a_later_success_clears_the_error() -> None:
    registry = FakeStartupRegistry(error=StartupRegistrationError("access denied"))
    presenter, view, _ = _presenter(StartupService(registry, COMMAND))
    presenter.set_start_with_windows(enabled=False)
    registry.error = None

    presenter.set_start_with_windows(enabled=True)

    assert view.latest.error == ""


def test_a_source_run_disables_the_checkbox_and_says_why() -> None:
    presenter, view, _ = _presenter(StartupService(FakeStartupRegistry(), None))

    presenter.load()

    assert (view.latest.start_enabled, view.latest.note) == (False, NOT_PACKAGED_NOTE)


def test_a_platform_without_startup_disables_the_checkbox_and_says_why() -> None:
    presenter, view, _ = _presenter(None)

    presenter.load()

    assert (view.latest.start_enabled, view.latest.note) == (False, NOT_SUPPORTED_NOTE)


@pytest.mark.parametrize("enabled", [True, False])
def test_without_a_startup_service_the_choice_is_still_saved(enabled: bool) -> None:
    presenter, _, store = _presenter(None)

    presenter.set_start_with_windows(enabled=enabled)

    assert store.settings.start_with_windows is enabled
