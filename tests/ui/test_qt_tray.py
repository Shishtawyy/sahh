import sys
from importlib import metadata
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from sahh.ui import app as tray_app
from sahh.ui.app import EXIT_OK, main, obtain_application, run_tray
from sahh.ui.presenters.tray import SystemTheme, TrayPresenter
from sahh.ui.qt import QtThemeSource, QtTrayView, color_scheme_to_theme
from sahh.ui.single_instance import SingleInstanceGuard
from tests.ui.fakes import FakeThemeSource


def test_gui_script_entry_point_is_installed() -> None:
    installed = metadata.entry_points()
    assert installed.select(group="gui_scripts", name="sahh-tray")


@pytest.mark.parametrize(
    ("scheme", "expected"),
    [
        (Qt.ColorScheme.Dark, SystemTheme.DARK),
        (Qt.ColorScheme.Light, SystemTheme.LIGHT),
        (Qt.ColorScheme.Unknown, SystemTheme.LIGHT),
    ],
)
def test_color_scheme_maps_to_system_theme(scheme: Qt.ColorScheme, expected: SystemTheme) -> None:
    assert color_scheme_to_theme(scheme) is expected


def test_qt_theme_source_notifies_subscribers_on_scheme_change(qapp: QApplication) -> None:
    source = QtThemeSource(qapp)
    observed: list[SystemTheme] = []
    source.subscribe(observed.append)

    assert isinstance(source.current_theme(), SystemTheme)
    qapp.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    qapp.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Light)

    assert observed == [SystemTheme.DARK, SystemTheme.LIGHT]
    source.close()
    source.close()
    qapp.styleHints().colorSchemeChanged.emit(Qt.ColorScheme.Dark)
    assert observed == [SystemTheme.DARK, SystemTheme.LIGHT]


def test_qt_tray_view_renders_menu_switches_icons_and_triggers_quit(
    qapp: QApplication,
) -> None:
    _ = qapp
    quit_calls = 0

    def record_quit() -> None:
        nonlocal quit_calls
        quit_calls += 1

    theme_source = FakeThemeSource(SystemTheme.LIGHT)
    view = QtTrayView()
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=record_quit,
        version_label="Sahh 0.1.0",
    )
    presenter.start()
    view.show()
    try:
        items = [action for action in view.menu.actions() if not action.isSeparator()]
        assert len(items) == 3
        header_action, placeholder_action, quit_action = items
        assert header_action.text() == "Sahh 0.1.0"
        assert not header_action.isEnabled()
        assert placeholder_action.text() == "Clipboard repair (coming soon)"
        assert not placeholder_action.isEnabled()
        assert quit_action.text() == "Quit"
        assert quit_action.isEnabled()

        # Triggering before a handler is attached is a safe no-op.
        quit_action.trigger()
        assert quit_calls == 0

        assert view.tray_icon.toolTip() == "Sahh 0.1.0"
        assert not view.tray_icon.icon().isNull()
        assert view.current_icon_path is not None
        assert view.current_icon_path.name == "tray-black.ico"

        theme_source.set_theme(SystemTheme.DARK)
        assert view.current_icon_path.name == "tray-white.ico"
        assert not view.tray_icon.icon().isNull()

        view.set_quit_handler(presenter.request_quit)
        quit_action.trigger()
        assert quit_calls == 1
    finally:
        view.hide()
        view.close()


def test_run_tray_rejects_second_instance_quietly_and_releases_lock(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    lock_path = tmp_path / "sahh-tray.lock"
    second_loop_ran = False
    nested_statuses: list[int] = []

    def second_loop(_application: QApplication) -> int:
        nonlocal second_loop_ran
        second_loop_ran = True
        return EXIT_OK

    def first_loop(_application: QApplication) -> int:
        nested_statuses.append(run_tray(["sahh-tray"], lock_path=lock_path, run_loop=second_loop))
        return EXIT_OK

    status = run_tray(
        ["sahh-tray"],
        lock_path=lock_path,
        theme_source=FakeThemeSource(SystemTheme.DARK),
        run_loop=first_loop,
    )
    assert status == EXIT_OK
    assert nested_statuses == [EXIT_OK]
    assert not second_loop_ran

    with SingleInstanceGuard(lock_path) as after_exit:
        assert after_exit.acquired


def test_main_exits_with_run_tray_status(monkeypatch: pytest.MonkeyPatch) -> None:
    received: list[list[str]] = []

    def fake_run_tray(argv: list[str]) -> int:
        received.append(list(argv))
        return EXIT_OK

    monkeypatch.setattr(sys, "argv", ["sahh-tray"])
    monkeypatch.setattr(tray_app, "run_tray", fake_run_tray)
    with pytest.raises(SystemExit) as raised:
        main()
    assert raised.value.code == EXIT_OK
    assert received == [["sahh-tray"]]


def test_run_tray_executes_real_event_loop_and_default_theme_source(
    qapp: QApplication, tmp_path: Path
) -> None:
    lock_path = tmp_path / "sahh-tray.lock"
    QTimer.singleShot(0, qapp.quit)
    assert run_tray(["sahh-tray"], lock_path=lock_path) == EXIT_OK


def test_obtain_application_reuses_or_creates_instance(qapp: QApplication) -> None:
    created: list[list[str]] = []

    def fake_create(args: list[str]) -> QApplication:
        created.append(args)
        return qapp

    assert obtain_application(["sahh-tray"], current=lambda: qapp, create=fake_create) is qapp
    assert created == []
    assert obtain_application(["sahh-tray"], current=lambda: None, create=fake_create) is qapp
    assert created == [["sahh-tray"]]
