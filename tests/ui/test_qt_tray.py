import logging
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from sahh.bootstrap import DesktopHooks, DesktopRuntime, Services
from sahh.core.clipboard_hotkey import ClipboardRepairHotkeyController
from sahh.core.clipboard_repair import ClipboardRepairDependencies, ClipboardRepairService
from sahh.core.history import FixHistory, FixRecord, FixTarget
from sahh.core.hotkey import (
    DEFAULT_CLIPBOARD_REPAIR_HOTKEY,
    DEFAULT_INPUT_BOX_HOTKEY,
    DEFAULT_LAYOUT_SWAP_HOTKEY,
    Hotkey,
    Modifier,
)
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.input_box import InputBoxDependencies, InputBoxService
from sahh.core.input_box_hotkey import InputBoxHotkeyController
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.core.undo import UndoService
from sahh.errors import HotkeyRegistrationError, PackValidationError
from sahh.fixers.preshape import PreshapeFactory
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
from sahh.ui.clipboard_settings_section import QtClipboardRepairSection
from sahh.ui.general_settings_section import QtGeneralSection
from sahh.ui.input_box import QtInputBox
from sahh.ui.input_box_settings_section import QtInputBoxSection
from sahh.ui.presenters.history import HistoryMenuPresenter
from sahh.ui.presenters.tray import SystemTheme, TrayHotkeyBinding, TrayPresenter
from sahh.ui.qt import HistoryHandlers, QtThemeSource, QtTrayView, color_scheme_to_theme
from sahh.ui.repair_prompt import QtRepairPrompt
from sahh.ui.settings_window import QtSettingsWindow, QtWrongLayoutSection
from sahh.ui.single_instance import SingleInstanceGuard
from tests.core.fakes import FakeClipboard, FakeClipboardWatcher, UppercaseFixer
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


def test_qt_tray_view_renders_menu_without_standalone_change_hotkey_and_triggers_settings_and_quit(
    qapp: QApplication,
) -> None:
    _ = qapp
    quit_calls = 0
    settings_calls = 0

    def record_quit() -> None:
        nonlocal quit_calls
        quit_calls += 1

    def record_settings() -> None:
        nonlocal settings_calls
        settings_calls += 1

    theme_source = FakeThemeSource(SystemTheme.LIGHT)
    arabic_layout = KeyboardLayout("ar-101", {"en": "Arabic"}, {KeyStroke("E00", 1): "\u0630"})
    view = QtTrayView()
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=record_quit,
        on_open_settings=record_settings,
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
        assert [action.text() for action in items] == [
            "Sahh 0.1.0",
            "Wrong-layout fix: Ctrl+\u0630",
            "Fix clipboard",
            "Recent fixes",
            "Settings\u2026",
            "About Sahh\u2026",
            "Report a bug\u2026",
            "Quit",
        ]
        assert "Change hotkey\u2026" not in [action.text() for action in items]
        (
            header_action,
            status_action,
            fix_clipboard_action,
            recent_action,
            settings_action,
            _about_action,
            _report_bug_action,
            quit_action,
        ) = items
        assert not header_action.isEnabled()
        assert not status_action.isEnabled()
        assert not fix_clipboard_action.isEnabled()
        assert recent_action.isEnabled()
        assert recent_action.menu() is view.recent_fixes_menu
        assert settings_action.isEnabled()
        assert quit_action.isEnabled()

        # Triggering before handlers are attached is a safe no-op.
        settings_action.trigger()
        quit_action.trigger()
        assert settings_calls == 0
        assert quit_calls == 0

        assert view.tray_icon.toolTip() == "Sahh 0.1.0"
        assert not view.tray_icon.icon().isNull()
        assert view.current_icon_path is not None
        assert view.current_icon_path.name == "tray-black.ico"

        theme_source.set_theme(SystemTheme.DARK)
        assert view.current_icon_path.name == "tray-white.ico"
        assert not view.tray_icon.icon().isNull()

        view.set_settings_handler(presenter.request_open_settings)
        view.set_quit_handler(presenter.request_quit)
        settings_action.trigger()
        quit_action.trigger()
        assert settings_calls == 1
        assert quit_calls == 1
        view.notify("Sahh", "Test tray notification")
    finally:
        view.hide()
        view.close()


def test_recent_fixes_submenu_refreshes_on_open_escapes_mnemonics_and_runs_undo_actions(
    qapp: QApplication,
) -> None:
    _ = qapp
    stamp = datetime(2026, 12, 16, 14, 5, tzinfo=UTC)
    history = FixHistory(clock=lambda: stamp)
    clipboard = FakeClipboard()
    undo_service = UndoService(history, clipboard)
    view = QtTrayView()
    history_presenter = HistoryMenuPresenter(
        view=view,
        history=history,
        undo_service=undo_service,
        notifier=view,
    )
    view.set_history_handlers(
        HistoryHandlers(
            on_about_to_show=history_presenter.refresh,
            on_restore_original=history_presenter.restore_original,
            on_copy_original=history_presenter.copy_original,
            on_copy_fixed=history_presenter.copy_fixed,
        )
    )
    history_presenter.refresh()
    try:
        empty_actions = view.recent_fixes_menu.actions()
        assert len(empty_actions) == 1
        assert empty_actions[0].text() == "No fixes yet"
        assert not empty_actions[0].isEnabled()

        # Recording fixes does not poll or mutate the menu until aboutToShow fires.
        history.record(
            FixRecord("baked_repair", "old-1", "R&D\r\nline two", 0.95, FixTarget.CLIPBOARD)
        )
        history.record(FixRecord("layout_swap", "hgsghl", "السلام", 1.0, FixTarget.IN_PLACE))
        assert [action.text() for action in view.recent_fixes_menu.actions()] == ["No fixes yet"]

        view.recent_fixes_menu.aboutToShow.emit()
        entry_actions = view.recent_fixes_menu.actions()
        assert len(entry_actions) == 2
        assert entry_actions[0].text() == "Wrong-layout fix (14:05): السلام"
        # Ampersand is doubled to '&&' so Qt renders a literal '&' instead of a mnemonic underline.
        assert entry_actions[1].text() == "Baked-text repair (14:05): R&&D line two"

        second_submenu = entry_actions[1].menu()
        assert isinstance(second_submenu, QMenu)
        sub_actions = second_submenu.actions()
        assert [action.text() for action in sub_actions] == [
            "Restore original",
            "Copy original",
            "Copy fixed",
        ]
        restore_action, copy_original_action, copy_fixed_action = sub_actions

        copy_fixed_action.trigger()
        assert clipboard.read_text() == "R&D\r\nline two"

        restore_action.trigger()
        assert clipboard.read_text() == "old-1"

        # The wrong-layout fix was pasted in place, so it has no Restore original.
        first_submenu = entry_actions[0].menu()
        assert isinstance(first_submenu, QMenu)
        assert [action.text() for action in first_submenu.actions()] == [
            "Copy original",
            "Copy fixed",
        ]
        first_submenu.actions()[0].trigger()
        assert clipboard.read_text() == "hgsghl"

        copy_original_action.trigger()
        assert clipboard.read_text() == "old-1"

        # Repeated refreshes and clearing history must not accumulate orphaned child QMenus.
        view.recent_fixes_menu.aboutToShow.emit()
        view.recent_fixes_menu.aboutToShow.emit()
        assert (
            len(
                view.recent_fixes_menu.findChildren(
                    QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly
                )
            )
            == 2
        )
        history.clear()
        view.recent_fixes_menu.aboutToShow.emit()
        assert (
            view.recent_fixes_menu.findChildren(
                QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly
            )
            == []
        )
    finally:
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


def test_run_tray_opens_single_settings_window_and_syncs_hotkey_with_tray_menu(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    closed = 0
    saved: list[AppSettings] = []
    registered: dict[Hotkey, object] = {}
    tray_views: list[QtTrayView] = []

    class _MemStore:
        def __init__(self) -> None:
            self._current = AppSettings()

        def load(self) -> AppSettings:
            return self._current

        def save(self, settings: AppSettings) -> None:
            self._current = settings
            saved.append(settings)

    class _MemBackend:
        def register(self, hotkey: Hotkey, callback: object) -> None:
            registered[hotkey] = callback

        def unregister(self, hotkey: Hotkey) -> None:
            registered.pop(hotkey, None)

    def fake_runtime_factory(_services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        assert isinstance(hooks.notifier, QtTrayView)
        tray_views.append(hooks.notifier)
        store = _MemStore()
        history = FixHistory()
        controller = LayoutHotkeyController(
            backend=_MemBackend(),
            settings_store=store,
            notifier=hooks.notifier,
            on_triggered=lambda: None,
        )

        def close_runtime() -> None:
            nonlocal closed
            closed += 1
            controller.stop()

        return DesktopRuntime(
            settings_store=store,
            history=history,
            undo_service=UndoService(history, FakeClipboard()),
            hotkey_controller=controller,
            display_layout=None,
            dispatch_native_message=lambda _addr: False,
            close=close_runtime,
        )

    def drive_loop(application: QApplication) -> int:
        view = tray_views[0]
        items = [action for action in view.menu.actions() if not action.isSeparator()]
        status_action = items[1]
        settings_action = items[4]
        assert status_action.text() == "Wrong-layout fix: Ctrl+Backquote"

        settings_action.trigger()
        settings_action.trigger()
        windows = [
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtSettingsWindow) and widget.isVisible()
        ]
        assert len(windows) == 1

        # Record Ctrl+Shift+L inside the live Settings window and verify tray label updates.
        section = windows[0].sections[0]
        assert isinstance(section, QtWrongLayoutSection)
        QTest.keyClick(
            section.recorder,
            Qt.Key.Key_L,
            Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier,
        )
        assert status_action.text() == "Wrong-layout fix: Ctrl+Shift+L"
        return EXIT_OK

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=fake_runtime_factory,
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

        store = _MemStore()
        controller = LayoutHotkeyController(
            backend=_TakenBackend(),
            settings_store=store,
            notifier=_SpyNotifier(),
            on_triggered=lambda: None,
        )
        return DesktopRuntime(
            settings_store=store,
            history=FixHistory(),
            undo_service=None,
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


@pytest.mark.usefixtures("qapp")
def test_fix_clipboard_action_shows_the_hotkey_and_runs_the_repair() -> None:
    view = QtTrayView()
    calls: list[str] = []
    presenter = TrayPresenter(
        view=view,
        theme_source=FakeThemeSource(SystemTheme.LIGHT),
        on_quit=lambda: None,
    )
    presenter.configure_fix_clipboard(lambda: calls.append("fix"))
    view.set_fix_clipboard_handler(presenter.request_fix_clipboard)
    presenter.configure_hotkey(TrayHotkeyBinding())
    presenter.start()
    presenter.set_clipboard_hotkey(Hotkey(Modifier.CTRL | Modifier.ALT, "Backquote"))
    try:
        action = next(item for item in view.menu.actions() if item.text().startswith("Fix"))
        assert action.text() == "Fix clipboard\tCtrl+Alt+Backquote"
        assert action.isEnabled()
        action.trigger()
        assert calls == ["fix"]
    finally:
        view.close()


def test_run_tray_wires_clipboard_repair_into_the_tray_prompt_and_settings(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    clipboard = FakeClipboard()
    clipboard.copy_from_another_application("broken text")
    watcher = FakeClipboardWatcher()
    tray_views: list[QtTrayView] = []
    registered: dict[Hotkey, Callable[[], None]] = {}
    closed: list[str] = []

    class _MemStore:
        def __init__(self) -> None:
            self._current = AppSettings()

        def load(self) -> AppSettings:
            return self._current

        def save(self, settings: AppSettings) -> None:
            self._current = settings

    class _MemBackend:
        def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
            registered[hotkey] = callback

        def unregister(self, hotkey: Hotkey) -> None:
            registered.pop(hotkey, None)

    def fake_runtime_factory(_services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        assert isinstance(hooks.notifier, QtTrayView)
        assert hooks.repair_prompt is not None
        tray_views.append(hooks.notifier)
        store = _MemStore()
        history = FixHistory()
        undo_service = UndoService(history, clipboard)
        repair = ClipboardRepairService(
            ClipboardRepairDependencies(
                clipboard=clipboard,
                watcher=watcher,
                fixer=UppercaseFixer(),
                history=history,
                undo_service=undo_service,
                settings_store=store,
                prompt=hooks.repair_prompt,
                notifier=hooks.notifier,
            )
        )

        def run_clipboard_fix() -> None:
            repair.fix_clipboard()

        clipboard_controller = ClipboardRepairHotkeyController(
            _MemBackend(), store, hooks.notifier, run_clipboard_fix
        )

        def close_runtime() -> None:
            clipboard_controller.stop()
            repair.stop()
            closed.append("closed")

        return DesktopRuntime(
            settings_store=store,
            history=history,
            undo_service=undo_service,
            hotkey_controller=None,
            display_layout=None,
            dispatch_native_message=None,
            close=close_runtime,
            clipboard_repair=repair,
            clipboard_hotkey_controller=clipboard_controller,
        )

    def drive_loop(application: QApplication) -> int:
        assert watcher.on_change is not None
        view = tray_views[0]
        items = [action for action in view.menu.actions() if not action.isSeparator()]
        fix_action, settings_action = items[2], items[4]
        assert fix_action.text() == "Fix clipboard\tCtrl+Alt+Backquote"

        registered[DEFAULT_CLIPBOARD_REPAIR_HOTKEY]()
        assert clipboard.read_text() == "BROKEN TEXT"
        prompts = [
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtRepairPrompt) and widget.isVisible()
        ]
        assert len(prompts) == 1
        assert prompts[0].action_button.text() == "Undo"
        QTest.mouseClick(prompts[0].action_button, Qt.MouseButton.LeftButton)
        assert clipboard.read_text() == "broken text"

        fix_action.trigger()
        assert clipboard.read_text() == "BROKEN TEXT"

        settings_action.trigger()
        window = next(
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtSettingsWindow) and widget.isVisible()
        )
        assert [type(section) for section in window.sections] == [
            QtWrongLayoutSection,
            QtClipboardRepairSection,
            QtInputBoxSection,
            QtGeneralSection,
        ]
        return EXIT_OK

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=fake_runtime_factory,
        run_loop=drive_loop,
        is_tray_available=lambda: True,
    )
    assert run_tray(["sahh-tray"], options) == EXIT_OK
    assert closed == ["closed"]
    assert watcher.on_change is None
    assert registered == {}


def test_qt_tray_view_forwards_about_and_report_a_bug(qapp: QApplication) -> None:
    _ = qapp
    calls: list[str] = []
    view = QtTrayView()
    presenter = TrayPresenter(view=view, theme_source=FakeThemeSource(), on_quit=lambda: None)
    presenter.configure_about(lambda: calls.append("about"))
    presenter.configure_report_bug(lambda: calls.append("bug"))
    presenter.start()
    view.set_about_handler(presenter.request_about)
    view.set_report_bug_handler(presenter.request_report_bug)
    try:
        by_text = {action.text(): action for action in view.menu.actions()}
        assert by_text["About Sahh\u2026"].isEnabled()
        assert by_text["Report a bug\u2026"].isEnabled()

        by_text["About Sahh\u2026"].trigger()
        by_text["Report a bug\u2026"].trigger()

        assert calls == ["about", "bug"]
    finally:
        view.close()


def _type_unicode_in_widget(target: QWidget, text: str) -> None:
    for character in text:
        press = QKeyEvent(QEvent.Type.KeyPress, 0, Qt.KeyboardModifier.NoModifier, character)
        release = QKeyEvent(QEvent.Type.KeyRelease, 0, Qt.KeyboardModifier.NoModifier, character)
        QApplication.sendEvent(target, press)
        QApplication.sendEvent(target, release)


def test_run_tray_wires_input_box_hotkey_pasting_settings_and_in_place_history(
    qapp: QApplication, tmp_path: Path
) -> None:
    _ = qapp
    clipboard = FakeClipboard()
    clipboard.copy_from_another_application("keep previous clipboard")
    pasted_texts: list[str] = []
    tray_views: list[QtTrayView] = []
    registered: dict[Hotkey, Callable[[], None]] = {}

    class _FakeFocus:
        def capture_focus(self) -> int | None:
            return 0xCAFE

        def restore_focus(self, _window: int) -> bool:
            return True

    class _FakeInjector:
        def copy(self) -> None:
            return None

        def paste(self) -> None:
            current = clipboard.read_text()
            if current is not None:
                pasted_texts.append(current)

    class _MemStore:
        def __init__(self) -> None:
            self._current = AppSettings()

        def load(self) -> AppSettings:
            return self._current

        def save(self, settings: AppSettings) -> None:
            self._current = settings

    class _MemBackend:
        def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
            registered[hotkey] = callback

        def unregister(self, hotkey: Hotkey) -> None:
            registered.pop(hotkey, None)

    def fake_runtime_factory(services: Services, hooks: DesktopHooks) -> DesktopRuntime:
        assert isinstance(hooks.notifier, QtTrayView)
        assert hooks.input_box is not None
        tray_views.append(hooks.notifier)
        store = _MemStore()
        history = FixHistory()
        undo_service = UndoService(history, clipboard)
        pack = services.packs.get("ar")
        fixers = {mode: PreshapeFactory(mode).create(pack) for mode in ShapingMode}
        input_box_service = InputBoxService(
            InputBoxDependencies(
                fixer_for_mode=fixers.__getitem__,
                input_box=hooks.input_box,
                clipboard=clipboard,
                input_injector=_FakeInjector(),
                focus_tracker=_FakeFocus(),
                notifier=hooks.notifier,
                history=history,
                settings_store=store,
            )
        )
        input_box_controller = InputBoxHotkeyController(
            backend=_MemBackend(),
            settings_store=store,
            notifier=hooks.notifier,
            on_triggered=input_box_service.trigger,
        )

        def close_runtime() -> None:
            input_box_controller.stop()
            input_box_service.close()

        return DesktopRuntime(
            settings_store=store,
            history=history,
            undo_service=undo_service,
            hotkey_controller=None,
            display_layout=None,
            dispatch_native_message=None,
            close=close_runtime,
            input_box_service=input_box_service,
            input_box_hotkey_controller=input_box_controller,
        )

    def drive_loop(application: QApplication) -> int:
        view = tray_views[0]
        assert DEFAULT_INPUT_BOX_HOTKEY in registered
        registered[DEFAULT_INPUT_BOX_HOTKEY]()

        boxes = [
            widget
            for widget in application.topLevelWidgets()
            if isinstance(widget, QtInputBox) and widget.isVisible()
        ]
        assert len(boxes) == 1
        _type_unicode_in_widget(boxes[0].editor, "سلام")
        QTest.keyClick(boxes[0].editor, Qt.Key.Key_Return)

        assert not boxes[0].isVisible()
        assert len(pasted_texts) == 1
        assert pasted_texts[0] != "سلام"
        assert clipboard.read_text() == "keep previous clipboard"

        view.recent_fixes_menu.aboutToShow.emit()
        entries = view.recent_fixes_menu.actions()
        assert len(entries) == 1
        assert entries[0].text().startswith("Pre-shaping")
        submenu = entries[0].menu()
        assert isinstance(submenu, QMenu)
        assert [action.text() for action in submenu.actions()] == [
            "Copy original",
            "Copy fixed",
        ]
        return EXIT_OK

    options = TrayOptions(
        lock_path=tmp_path / "sahh-tray.lock",
        settings_path=tmp_path / "settings.toml",
        runtime_factory=fake_runtime_factory,
        run_loop=drive_loop,
        is_tray_available=lambda: True,
    )
    assert run_tray(["sahh-tray"], options) == EXIT_OK
    assert registered == {}
