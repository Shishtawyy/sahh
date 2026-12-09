import logging
import sys
from importlib import metadata
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication

from sahh.bootstrap import DesktopHooks, DesktopRuntime, Services
from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.settings import AppSettings
from sahh.errors import HotkeyRegistrationError, PackValidationError
from sahh.ui import app as tray_app
from sahh.ui.app import (
    EXIT_ERROR,
    EXIT_OK,
    TrayOptions,
    default_settings_path,
    main,
    obtain_application,
    run_tray,
)
from sahh.ui.presenters.tray import SystemTheme, TrayHotkeyBinding, TrayPresenter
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
    arabic_layout = KeyboardLayout("ar-101", {"en": "Arabic"}, {KeyStroke("E00", 1): "\u0630"})
    view = QtTrayView()
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=record_quit,
        version_label="Sahh 0.1.0",
    )
    presenter.configure_hotkey(
        TrayHotkeyBinding(
            supported=True,
            initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY,
            display_layout=arabic_layout,
        )
    )
    presenter.start()
    view.show()
    try:
        items = [action for action in view.menu.actions() if not action.isSeparator()]
        assert len(items) == 5
        header_action, status_action, change_action, placeholder_action, quit_action = items
        assert header_action.text() == "Sahh 0.1.0"
        assert not header_action.isEnabled()
        assert status_action.text() == "Wrong-layout fix: Ctrl+\u0630"
        assert not status_action.isEnabled()
        assert change_action.text() == "Change hotkey\u2026"
        assert not change_action.isEnabled()
        assert placeholder_action.text() == "Clipboard repair (coming soon)"
        assert not placeholder_action.isEnabled()
        assert quit_action.text() == "Quit"
        assert quit_action.isEnabled()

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


def test_qt_tray_view_triggers_hotkey_change_and_shows_notifications(
    qapp: QApplication,
) -> None:
    _ = qapp
    theme_source = FakeThemeSource(SystemTheme.LIGHT)
    arabic_layout = KeyboardLayout("ar-101", {"en": "Arabic"}, {KeyStroke("E00", 1): "\u0630"})
    change_calls = 0

    def fake_change_hotkey() -> Hotkey | None:
        nonlocal change_calls
        change_calls += 1
        return Hotkey(Modifier.CTRL | Modifier.ALT, "K")

    view = QtTrayView()
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=lambda: None,
        version_label="Sahh 0.1.0",
    )
    presenter.configure_hotkey(
        TrayHotkeyBinding(
            supported=True,
            initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY,
            display_layout=arabic_layout,
            on_change_hotkey=fake_change_hotkey,
        )
    )
    presenter.start()
    view.show()
    try:
        items = [action for action in view.menu.actions() if not action.isSeparator()]
        _, status_action, change_action, _, _ = items
        assert change_action.isEnabled()

        # Triggering before a handler is attached is a safe no-op.
        change_action.trigger()
        assert change_calls == 0

        view.set_change_hotkey_handler(presenter.request_change_hotkey)
        change_action.trigger()
        assert change_calls == 1
        assert status_action.text() == "Wrong-layout fix: Ctrl+Alt+K"

        view.notify("Sahh", "Test tray notification")
    finally:
        view.hide()
        view.close()


def test_run_tray_rejects_second_instance_quietly_and_releases_lock(
    qapp: QApplication, tmp_path: Path, caplog: pytest.LogCaptureFixture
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
        nested_statuses.append(
            run_tray(
                ["sahh-tray"],
                TrayOptions(
                    lock_path=lock_path,
                    run_loop=second_loop,
                    is_tray_available=lambda: True,
                ),
            )
        )
        return EXIT_OK

    with caplog.at_level(logging.INFO, logger="sahh.ui.app"):
        status = run_tray(
            ["sahh-tray"],
            TrayOptions(
                lock_path=lock_path,
                theme_source=FakeThemeSource(SystemTheme.DARK),
                run_loop=first_loop,
                is_tray_available=lambda: True,
            ),
        )
    assert status == EXIT_OK
    assert nested_statuses == [EXIT_OK]
    assert not second_loop_ran
    assert any("started" in record.message for record in caplog.records)
    assert any("another sahh-tray instance" in record.message for record in caplog.records)

    with SingleInstanceGuard(lock_path) as after_exit:
        assert after_exit.acquired


def test_run_tray_returns_error_when_system_tray_is_unavailable(
    qapp: QApplication, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _ = qapp
    lock_path = tmp_path / "sahh-tray.lock"
    loop_ran = False

    def should_not_run(_application: QApplication) -> int:
        nonlocal loop_ran
        loop_ran = True
        return EXIT_OK

    with caplog.at_level(logging.ERROR, logger="sahh.ui.app"):
        status = run_tray(
            ["sahh-tray"],
            TrayOptions(
                lock_path=lock_path,
                run_loop=should_not_run,
                is_tray_available=lambda: False,
            ),
        )
    assert status == EXIT_ERROR
    assert not loop_ran
    assert any("system tray" in record.message.lower() for record in caplog.records)
    with SingleInstanceGuard(lock_path) as after_exit:
        assert after_exit.acquired


def test_run_tray_logs_pack_error_at_startup_and_returns_error(
    qapp: QApplication, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    _ = qapp
    lock_path = tmp_path / "sahh-tray.lock"
    loop_ran = False

    def failing_services() -> Services:
        source = "pack.toml"
        detail = "invalid schema"
        raise PackValidationError(source, detail)

    def should_not_run(_application: QApplication) -> int:
        nonlocal loop_ran
        loop_ran = True
        return EXIT_OK

    with caplog.at_level(logging.ERROR, logger="sahh.ui.app"):
        status = run_tray(
            ["sahh-tray"],
            TrayOptions(
                lock_path=lock_path,
                services_factory=failing_services,
                run_loop=should_not_run,
                is_tray_available=lambda: True,
            ),
        )
    assert status == EXIT_ERROR
    assert not loop_ran
    assert "pack.toml: invalid schema" in caplog.text
    with SingleInstanceGuard(lock_path) as after_exit:
        assert after_exit.acquired


def test_main_configures_logging_and_exits_with_run_tray_status(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []

    class FakeLoggingHandle:
        def close(self) -> None:
            events.append("close")

    def fake_configure_logging() -> FakeLoggingHandle:
        events.append("configure")
        return FakeLoggingHandle()

    def fake_run_tray(argv: list[str]) -> int:
        events.append(f"run:{argv[0]}")
        return EXIT_OK

    monkeypatch.setattr(sys, "argv", ["sahh-tray"])
    monkeypatch.setattr(tray_app, "configure_tray_logging", fake_configure_logging)
    monkeypatch.setattr(tray_app, "run_tray", fake_run_tray)
    with pytest.raises(SystemExit) as raised:
        main()
    assert raised.value.code == EXIT_OK
    assert events == ["configure", "run:sahh-tray", "close"]


def test_run_tray_executes_real_event_loop_and_default_theme_source(
    qapp: QApplication, tmp_path: Path
) -> None:
    lock_path = tmp_path / "sahh-tray.lock"
    settings_path = tmp_path / "settings.toml"
    QTimer.singleShot(0, qapp.quit)
    options = TrayOptions(
        lock_path=lock_path,
        settings_path=settings_path,
        is_tray_available=lambda: True,
        platform="linux",
    )
    assert run_tray(["sahh-tray"], options) == EXIT_OK
    assert default_settings_path(str(tmp_path)) == tmp_path / "Sahh" / "settings.toml"
    assert default_settings_path(str(tmp_path / "Sahh")) == tmp_path / "Sahh" / "settings.toml"
    assert default_settings_path("").name == "settings.toml"
    assert default_settings_path().name == "settings.toml"


def test_run_tray_installs_native_filter_and_rebinds_hotkey_through_runtime(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    closed = 0
    saved: list[AppSettings] = []
    registered: dict[Hotkey, object] = {}

    class _MemStore:
        def load(self) -> AppSettings:
            return AppSettings()

        def save(self, settings: AppSettings) -> None:
            saved.append(settings)

    class _MemBackend:
        def register(self, hotkey: Hotkey, callback: object) -> None:
            registered[hotkey] = callback

        def unregister(self, hotkey: Hotkey) -> None:
            registered.pop(hotkey, None)

    controller_holder: list[LayoutHotkeyController] = []

    def fake_runtime_factory(_services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        controller = LayoutHotkeyController(
            backend=_MemBackend(),
            settings_store=_MemStore(),
            notifier=hooks.notifier,
            on_triggered=lambda: None,
        )
        controller_holder.append(controller)

        def close_runtime() -> None:
            nonlocal closed
            closed += 1
            controller.stop()

        return DesktopRuntime(
            hotkey_controller=controller,
            display_layout=None,
            dispatch_native_message=lambda _addr: False,
            close=close_runtime,
        )

    prompts: list[Hotkey | None] = [None, Hotkey(Modifier.CTRL | Modifier.SHIFT, "L")]

    def fake_prompt(_current: Hotkey | None, _layout: KeyboardLayout | None) -> Hotkey | None:
        return prompts.pop(0)

    def drive_loop(_application: QApplication) -> int:
        # Exercise both cancelling and confirming the hotkey prompt via _rebind_hotkey.
        tray_app._rebind_hotkey(controller_holder[0], None, fake_prompt)
        tray_app._rebind_hotkey(controller_holder[0], None, fake_prompt)
        return EXIT_OK

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=fake_runtime_factory,
        prompt_hotkey=fake_prompt,
        run_loop=drive_loop,
        is_tray_available=lambda: True,
    )
    assert run_tray(["sahh-tray"], options) == EXIT_OK
    assert [item.layout_swap_hotkey for item in saved] == [
        Hotkey(Modifier.CTRL | Modifier.SHIFT, "L")
    ]
    assert closed == 1
    assert registered == {}


def test_run_tray_notifies_startup_hotkey_conflict_after_tray_icon_is_visible(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    state_at_notify: list[tuple[bool, bool]] = []

    class _TakenBackend:
        def register(self, hotkey: Hotkey, _callback: object) -> None:
            message = f"{hotkey} is in use by another application"
            raise HotkeyRegistrationError(message)

        def unregister(self, _hotkey: Hotkey) -> None:
            return None

    class _MemStore:
        def load(self) -> AppSettings:
            return AppSettings()

        def save(self, _settings: AppSettings) -> None:
            return None

    def fake_runtime_factory(_services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        class _SpyNotifier:
            def notify(self, title: str, message: str) -> None:
                assert isinstance(hooks.notifier, QtTrayView)
                state_at_notify.append(
                    (
                        hooks.notifier.tray_icon.isVisible(),
                        not hooks.notifier.tray_icon.icon().isNull(),
                    )
                )
                hooks.notifier.notify(title, message)

        controller = LayoutHotkeyController(
            backend=_TakenBackend(),
            settings_store=_MemStore(),
            notifier=_SpyNotifier(),
            on_triggered=lambda: None,
        )
        return DesktopRuntime(
            hotkey_controller=controller,
            display_layout=None,
            dispatch_native_message=None,
            close=controller.stop,
        )

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=fake_runtime_factory,
        run_loop=lambda _application: EXIT_OK,
        is_tray_available=lambda: True,
    )
    assert run_tray(["sahh-tray"], options) == EXIT_OK
    assert state_at_notify == [(True, True)]


def test_obtain_application_reuses_or_creates_instance(qapp: QApplication) -> None:
    created: list[list[str]] = []

    def fake_create(args: list[str]) -> QApplication:
        created.append(args)
        return qapp

    assert obtain_application(["sahh-tray"], current=lambda: qapp, create=fake_create) is qapp
    assert created == []
    assert obtain_application(["sahh-tray"], current=lambda: None, create=fake_create) is qapp
    assert created == [["sahh-tray"]]
