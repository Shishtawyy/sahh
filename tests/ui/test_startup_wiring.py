import logging
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from sahh.bootstrap import DesktopHooks, DesktopRuntime, Services
from sahh.core.history import FixHistory
from sahh.core.settings import AppSettings
from sahh.core.startup import StartupService
from sahh.errors import StartupBlockedError, StartupRegistrationError
from sahh.ui.app import EXIT_OK, TrayOptions, run_tray
from sahh.ui.general_settings_section import QtGeneralSection
from sahh.ui.settings_window import QtSettingsWindow
from tests.core.fakes import FakeStartupRegistry

COMMAND = r'"C:\Sahh\sahh-tray.exe"'


class _Store:
    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def load(self) -> AppSettings:
        return self._settings

    def save(self, settings: AppSettings) -> None:
        self._settings = settings


def _options(
    tmp_path: Path, settings: AppSettings, startup: StartupService | None, drive: object = None
) -> TrayOptions:
    def runtime_factory(_services: Services, _hooks: DesktopHooks) -> DesktopRuntime:
        return DesktopRuntime(
            settings_store=_Store(settings),
            history=FixHistory(),
            undo_service=None,
            hotkey_controller=None,
            display_layout=None,
            dispatch_native_message=None,
            close=lambda: None,
            startup=startup,
        )

    def run_loop(application: QApplication) -> int:
        if callable(drive):
            drive(application)
        return EXIT_OK

    return TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=runtime_factory,
        run_loop=run_loop,
        is_tray_available=lambda: True,
    )


def test_the_saved_choice_is_applied_at_startup(qapp: QApplication, tmp_path: Path) -> None:
    _ = qapp
    registry = FakeStartupRegistry(stored=r'"D:\Moved\sahh-tray.exe"')
    options = _options(tmp_path, AppSettings(), StartupService(registry, COMMAND))

    assert run_tray(["sahh-tray"], options) == EXIT_OK

    assert registry.stored == COMMAND


def test_a_disabled_choice_removes_the_entry_at_startup(qapp: QApplication, tmp_path: Path) -> None:
    _ = qapp
    registry = FakeStartupRegistry(stored=COMMAND)
    options = _options(
        tmp_path, AppSettings(start_with_windows=False), StartupService(registry, COMMAND)
    )

    assert run_tray(["sahh-tray"], options) == EXIT_OK

    assert registry.stored is None


def test_a_registry_failure_at_startup_is_logged_and_the_tray_still_runs(
    qapp: QApplication, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _ = qapp
    registry = FakeStartupRegistry(error=StartupRegistrationError("access denied"))
    options = _options(tmp_path, AppSettings(), StartupService(registry, COMMAND))

    with caplog.at_level(logging.WARNING):
        status = run_tray(["sahh-tray"], options)

    assert status == EXIT_OK
    assert "access denied" in caplog.text


def test_an_entry_the_user_turned_off_elsewhere_is_logged_without_a_warning(
    qapp: QApplication, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _ = qapp
    registry = FakeStartupRegistry(error=StartupBlockedError("turned off in Task Manager"))
    options = _options(tmp_path, AppSettings(), StartupService(registry, COMMAND))

    with caplog.at_level(logging.INFO):
        status = run_tray(["sahh-tray"], options)

    assert status == EXIT_OK
    blocked = [record for record in caplog.records if "Task Manager" in record.getMessage()]
    assert [record.levelno for record in blocked] == [logging.INFO]


def test_the_settings_window_ends_with_the_general_section(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    found: list[type] = []

    def drive(application: QApplication) -> None:
        window = next(
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtSettingsWindow)
        )
        found.extend(type(section) for section in window.sections)

    options = _options(tmp_path, AppSettings(), None, drive)

    assert run_tray(["sahh-tray"], options) == EXIT_OK

    assert found[-1] is QtGeneralSection
