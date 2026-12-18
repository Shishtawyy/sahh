"""Entry point and application wiring for the ``sahh-tray`` desktop shell."""

import logging
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from platform import platform as describe_platform

from PySide6.QtCore import QCoreApplication, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon, QWidget

from sahh.bootstrap import (
    DesktopHooks,
    DesktopRuntime,
    Services,
    build_desktop_runtime,
    build_services,
)
from sahh.core.hotkey import Hotkey
from sahh.core.ports import UrlOpener
from sahh.errors import (
    PlatformError,
    SahhError,
    StartupBlockedError,
    StartupRegistrationError,
)
from sahh.ui.about_window import QtAboutWindow
from sahh.ui.clipboard_settings_section import QtClipboardRepairSection
from sahh.ui.general_settings_section import QtGeneralSection
from sahh.ui.icons import app_icon_path
from sahh.ui.input_box import QtInputBox
from sahh.ui.input_box_settings_section import QtInputBoxSection
from sahh.ui.logging_setup import APP_DATA_DIR_NAME, configure_tray_logging
from sahh.ui.presenters.about import AboutPresenter, BugReportPresenter
from sahh.ui.presenters.clipboard_settings import ClipboardRepairSectionPresenter
from sahh.ui.presenters.general_settings import GeneralSectionPresenter
from sahh.ui.presenters.history import HistoryMenuPresenter
from sahh.ui.presenters.input_box import InputBoxPresenter
from sahh.ui.presenters.input_box_settings import InputBoxSectionPresenter
from sahh.ui.presenters.repair_prompt import RepairPromptPresenter
from sahh.ui.presenters.settings import (
    SettingsWindowPresenter,
    WrongLayoutSectionPresenter,
)
from sahh.ui.presenters.tray import (
    PRODUCT_NAME,
    ThemeSource,
    TrayHotkeyBinding,
    TrayPresenter,
)
from sahh.ui.qt import HistoryHandlers, QtNativeHotkeyFilter, QtThemeSource, QtTrayView
from sahh.ui.repair_prompt import QtRepairPrompt
from sahh.ui.settings_window import QtSettingsWindow, QtWrongLayoutSection
from sahh.ui.single_instance import SingleInstanceGuard
from sahh.ui.target_popup import QtTargetLayoutPicker
from sahh.ui.url_opener import QtUrlOpener
from sahh.version import installed_version

logger = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_ERROR = 1
SETTINGS_FILENAME = "settings.toml"


def default_settings_path(base_dir: str | None = None) -> Path:
    """Return the ``settings.toml`` path under the per-user configuration directory."""
    raw = (
        base_dir
        if base_dir is not None
        else QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppConfigLocation)
    )
    directory = Path(raw) if raw else Path(tempfile.gettempdir())
    if directory.name.lower() != APP_DATA_DIR_NAME.lower():
        directory = directory / APP_DATA_DIR_NAME
    return directory / SETTINGS_FILENAME


@dataclass(frozen=True, slots=True)
class TrayOptions:
    """Injectable runtime dependencies for ``run_tray``."""

    lock_path: Path | None = None
    settings_path: Path | None = None
    theme_source: ThemeSource | None = None
    run_loop: Callable[[QApplication], int] | None = None
    services_factory: Callable[[], Services] = build_services
    runtime_factory: Callable[[Services, DesktopHooks], DesktopRuntime] = build_desktop_runtime
    is_tray_available: Callable[[], bool] = QSystemTrayIcon.isSystemTrayAvailable
    platform: str = sys.platform
    url_opener: UrlOpener | None = None
    windows_version: Callable[[], str] = describe_platform


def main() -> None:
    """Start the single-instance system tray application and exit with its status."""
    logging_handle = configure_tray_logging()
    status = run_tray(sys.argv)
    logging_handle.close()
    sys.exit(status)


def run_tray(argv: Sequence[str] = (), options: TrayOptions | None = None) -> int:
    """Run one tray session, or return 0 immediately if an instance is already running."""
    active = options if options is not None else TrayOptions()
    guard = SingleInstanceGuard(active.lock_path)
    if not guard.try_acquire():
        logger.info("another sahh-tray instance holds %s; exiting", guard.path)
        return EXIT_OK

    try:
        application = obtain_application(argv)
        # A tray application stays alive with no top-level window open.
        application.setQuitOnLastWindowClosed(False)
        application.setApplicationName(PRODUCT_NAME)
        application.setWindowIcon(QIcon(str(app_icon_path())))

        if not active.is_tray_available():
            logger.error("system tray is not available in this desktop session")
            return EXIT_ERROR

        # Verify language-pack and fixer discovery at startup so misconfigurations are logged
        # and exit with a non-zero status rather than failing silently without a console.
        try:
            services = active.services_factory()
        except SahhError:
            logger.exception("failed to load language packs or fixers")
            return EXIT_ERROR

        return _run_configured_shell(application, services, active)
    finally:
        guard.release()


def _run_configured_shell(
    application: QApplication, services: Services, active: TrayOptions
) -> int:
    qt_theme_source, active_theme_source = _theme_sources(application, active)

    settings_path = (
        active.settings_path if active.settings_path is not None else default_settings_path()
    )
    view = QtTrayView()
    picker = QtTargetLayoutPicker()
    prompt_view, prompt_presenter = _build_repair_prompt(view)
    input_box_view, input_box_presenter = _build_input_box()
    runtime = active.runtime_factory(
        services,
        DesktopHooks(
            settings_path=settings_path,
            notifier=view,
            target_picker=picker,
            platform=active.platform,
            repair_prompt=prompt_presenter,
            input_box=input_box_presenter,
        ),
    )
    native_filter = (
        QtNativeHotkeyFilter(runtime.dispatch_native_message)
        if runtime.dispatch_native_message is not None
        else None
    )
    if native_filter is not None:
        application.installNativeEventFilter(native_filter)
    settings_window: QtSettingsWindow | None = None
    about_window: QtAboutWindow | None = None
    try:
        presenter: TrayPresenter | None = None

        def sync_tray_hotkey(hotkey: Hotkey | None) -> None:
            if presenter is not None:
                presenter.set_active_hotkey(hotkey)

        def sync_clipboard_hotkey(hotkey: Hotkey | None) -> None:
            if presenter is not None:
                presenter.set_clipboard_hotkey(hotkey)

        settings_window, settings_presenter = _build_settings_window(
            runtime, sync_tray_hotkey, sync_clipboard_hotkey
        )

        history_presenter = HistoryMenuPresenter(
            view=view,
            history=runtime.history,
            undo_service=runtime.undo_service,
            notifier=view,
        )

        presenter = TrayPresenter(
            view=view,
            theme_source=active_theme_source,
            on_quit=application.quit,
            on_open_settings=settings_presenter.open,
        )
        presenter.configure_hotkey(_build_hotkey_binding(runtime))
        _connect_fix_clipboard(runtime, presenter, view)
        about_window = _connect_about_and_bug_report(presenter, view, active, runtime)
        view.set_quit_handler(presenter.request_quit)
        view.set_settings_handler(presenter.request_open_settings)
        _connect_history(view, history_presenter)
        presenter.start()
        view.show()
        # Register the hotkeys only after the tray icon is visible so any registration
        # conflict notification can be displayed by the platform tray.
        _start_runtime(runtime, presenter, view)
        logger.info("sahh-tray started")

        runner = active.run_loop if active.run_loop is not None else _exec_application
        return runner(application)
    finally:
        if native_filter is not None:
            application.removeNativeEventFilter(native_filter)
        runtime.close()
        input_box_view.close()
        input_box_view.deleteLater()
        prompt_view.close()
        prompt_view.deleteLater()
        _discard(settings_window)
        _discard(about_window)
        view.close()
        if qt_theme_source is not None:
            qt_theme_source.close()


def _start_runtime(runtime: DesktopRuntime, presenter: TrayPresenter, view: QtTrayView) -> None:
    if runtime.hotkey_controller is not None:
        presenter.set_active_hotkey(runtime.hotkey_controller.start())
    _start_clipboard_repair(runtime, presenter, view)
    _apply_startup_setting(runtime)
    if runtime.input_box_hotkey_controller is not None:
        runtime.input_box_hotkey_controller.start()


def _discard(window: QWidget | None) -> None:
    if window is not None:
        window.close()
        window.deleteLater()


def _theme_sources(
    application: QApplication, active: TrayOptions
) -> tuple[QtThemeSource | None, ThemeSource]:
    """Return the Qt theme source to close later, if one is created, and the one to use."""
    if active.theme_source is not None:
        return None, active.theme_source
    qt_theme_source = QtThemeSource(application)
    return qt_theme_source, qt_theme_source


def _build_repair_prompt(view: QtTrayView) -> tuple[QtRepairPrompt, RepairPromptPresenter]:
    prompt_view = QtRepairPrompt(anchor=view.tray_icon.geometry)
    prompt_presenter = RepairPromptPresenter(prompt_view)
    prompt_view.bind_presenter(prompt_presenter)
    return prompt_view, prompt_presenter


def _build_input_box() -> tuple[QtInputBox, InputBoxPresenter]:
    box_view = QtInputBox()
    box_presenter = InputBoxPresenter(box_view)
    box_view.bind_presenter(box_presenter)
    return box_view, box_presenter


def _build_settings_window(
    runtime: DesktopRuntime,
    on_layout_hotkey_changed: Callable[[Hotkey | None], None],
    on_clipboard_hotkey_changed: Callable[[Hotkey | None], None],
) -> tuple[QtSettingsWindow, SettingsWindowPresenter]:
    wrong_layout_section = QtWrongLayoutSection(display_layout=runtime.display_layout)
    clipboard_section = QtClipboardRepairSection(display_layout=runtime.display_layout)
    input_box_section = QtInputBoxSection(display_layout=runtime.display_layout)
    general_section = QtGeneralSection()
    settings_window = QtSettingsWindow(
        sections=(wrong_layout_section, clipboard_section, input_box_section, general_section)
    )
    wrong_layout_presenter = WrongLayoutSectionPresenter(
        view=wrong_layout_section,
        settings_store=runtime.settings_store,
        hotkey_rebinder=runtime.hotkey_controller,
        display_layout=runtime.display_layout,
        on_hotkey_changed=on_layout_hotkey_changed,
    )
    wrong_layout_section.bind_presenter(wrong_layout_presenter)
    clipboard_presenter = ClipboardRepairSectionPresenter(
        view=clipboard_section,
        settings_store=runtime.settings_store,
        hotkey_rebinder=runtime.clipboard_hotkey_controller,
        display_layout=runtime.display_layout,
        on_hotkey_changed=on_clipboard_hotkey_changed,
    )
    clipboard_section.bind_presenter(clipboard_presenter)
    input_box_presenter = InputBoxSectionPresenter(
        view=input_box_section,
        settings_store=runtime.settings_store,
        hotkey_rebinder=runtime.input_box_hotkey_controller,
        display_layout=runtime.display_layout,
    )
    input_box_section.bind_presenter(input_box_presenter)
    general_presenter = GeneralSectionPresenter(
        view=general_section,
        settings_store=runtime.settings_store,
        startup=runtime.startup,
    )
    general_section.bind_presenter(general_presenter)
    settings_presenter = SettingsWindowPresenter(
        window=settings_window,
        sections=(
            wrong_layout_presenter,
            clipboard_presenter,
            input_box_presenter,
            general_presenter,
        ),
    )
    return settings_window, settings_presenter


def _connect_history(view: QtTrayView, history_presenter: HistoryMenuPresenter) -> None:
    view.set_history_handlers(
        HistoryHandlers(
            on_about_to_show=history_presenter.refresh,
            on_restore_original=history_presenter.restore_original,
            on_copy_original=history_presenter.copy_original,
            on_copy_fixed=history_presenter.copy_fixed,
        )
    )
    history_presenter.refresh()


def _connect_about_and_bug_report(
    presenter: TrayPresenter, view: QtTrayView, active: TrayOptions, runtime: DesktopRuntime
) -> QtAboutWindow:
    opener = active.url_opener if active.url_opener is not None else QtUrlOpener()
    version = installed_version()
    about_window = QtAboutWindow()
    about_presenter = AboutPresenter(about_window, opener, view, version, runtime.update_channel)
    about_window.bind_presenter(about_presenter)
    bug_presenter = BugReportPresenter(opener, view, version, active.windows_version())
    presenter.configure_about(about_presenter.open)
    presenter.configure_report_bug(bug_presenter.open_form)
    view.set_about_handler(presenter.request_about)
    view.set_report_bug_handler(presenter.request_report_bug)
    return about_window


def _connect_fix_clipboard(
    runtime: DesktopRuntime, presenter: TrayPresenter, view: QtTrayView
) -> None:
    repair = runtime.clipboard_repair
    if repair is not None:

        def fix_clipboard() -> None:
            repair.fix_clipboard()

        presenter.configure_fix_clipboard(fix_clipboard)
    view.set_fix_clipboard_handler(presenter.request_fix_clipboard)


def _start_clipboard_repair(
    runtime: DesktopRuntime, presenter: TrayPresenter, view: QtTrayView
) -> None:
    if runtime.clipboard_hotkey_controller is not None:
        presenter.set_clipboard_hotkey(runtime.clipboard_hotkey_controller.start())
    if runtime.clipboard_repair is None:
        return
    try:
        runtime.clipboard_repair.start()
    except PlatformError as error:
        # The manual action and its hotkey still work without the watcher.
        logger.warning("cannot watch the clipboard: %s", error)
        view.notify(PRODUCT_NAME, f"Copied text will not be checked: {error}")


def _apply_startup_setting(runtime: DesktopRuntime) -> None:
    if runtime.startup is None:
        return
    enabled = runtime.settings_store.load().start_with_windows
    try:
        runtime.startup.apply(enabled=enabled)
    except StartupBlockedError as error:
        # The user's choice in Task Manager or a policy wins, at every start; nothing failed.
        logger.info("the sign-in entry is left as set outside Sahh: %s", error)
    except StartupRegistrationError as error:
        # A sign-in entry that cannot change is not worth stopping the tray for.
        logger.warning("cannot update the sign-in entry: %s", error)


def _build_hotkey_binding(runtime: DesktopRuntime) -> TrayHotkeyBinding:
    return TrayHotkeyBinding(
        supported=runtime.hotkey_controller is not None,
        initial_hotkey=None,
        display_layout=runtime.display_layout,
    )


def obtain_application(
    argv: Sequence[str],
    current: Callable[[], QCoreApplication | None] = QApplication.instance,
    create: Callable[[list[str]], QApplication] = QApplication,
) -> QApplication:
    """Return the running ``QApplication`` if one exists, otherwise create one."""
    existing = current()
    if isinstance(existing, QApplication):
        return existing
    return create(list(argv))


def _exec_application(application: QApplication) -> int:
    return int(application.exec())
