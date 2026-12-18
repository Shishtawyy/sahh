from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from sahh.bootstrap import DesktopHooks, DesktopRuntime, Services
from sahh.core.history import FixHistory
from sahh.core.links import GITHUB_UPDATES, STORE_UPDATES, UpdateChannel, bug_report_url
from sahh.core.settings import AppSettings
from sahh.ui.about_window import QtAboutWindow
from sahh.ui.app import EXIT_OK, TrayOptions, run_tray
from sahh.ui.qt import QtTrayView
from sahh.version import installed_version


class _Store:
    def load(self) -> AppSettings:
        return AppSettings()

    def save(self, settings: AppSettings) -> None:
        del settings


class _Opener:
    def __init__(self) -> None:
        self.opened: list[str] = []

    def open_url(self, url: str) -> bool:
        self.opened.append(url)
        return True


@pytest.mark.parametrize("updates", [GITHUB_UPDATES, STORE_UPDATES])
def test_about_and_report_a_bug_are_wired_into_the_tray(
    qapp: QApplication, tmp_path: Path, updates: UpdateChannel
) -> None:
    _ = qapp
    opener = _Opener()
    tray_views: list[QtTrayView] = []

    def runtime_factory(_services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        assert isinstance(hooks.notifier, QtTrayView)
        tray_views.append(hooks.notifier)
        return DesktopRuntime(
            settings_store=_Store(),
            history=FixHistory(),
            undo_service=None,
            hotkey_controller=None,
            display_layout=None,
            dispatch_native_message=None,
            close=lambda: None,
            update_channel=updates,
        )

    def drive(application: QApplication) -> int:
        actions = {action.text(): action for action in tray_views[0].menu.actions()}
        actions["Report a bug\u2026"].trigger()
        actions["About Sahh\u2026"].trigger()
        windows = [
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtAboutWindow) and widget.isVisible()
        ]
        assert len(windows) == 1
        windows[0].check_button.click()
        return EXIT_OK

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=runtime_factory,
        run_loop=drive,
        is_tray_available=lambda: True,
        url_opener=opener,
        windows_version=lambda: "Windows-Test-1",
    )

    assert run_tray(["sahh-tray"], options) == EXIT_OK

    assert opener.opened == [
        bug_report_url(installed_version() or "unknown", "Windows-Test-1"),
        updates.url,
    ]
