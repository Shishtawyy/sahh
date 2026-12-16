"""Entry point and application wiring for the ``sahh-tray`` desktop shell."""

import logging
import sys
import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QStandardPaths
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QSystemTrayIcon

from sahh.bootstrap import (
    DesktopHooks,
    DesktopRuntime,
    Services,
    build_desktop_runtime,
    build_services,
)
from sahh.core.hotkey import Hotkey
from sahh.errors import SahhError
from sahh.ui.icons import app_icon_path
from sahh.ui.logging_setup import APP_DATA_DIR_NAME, configure_tray_logging
from sahh.ui.presenters.history import HistoryMenuPresenter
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
from sahh.ui.settings_window import QtSettingsWindow, QtWrongLayoutSection
from sahh.ui.single_instance import SingleInstanceGuard
from sahh.ui.target_popup import QtTargetLayoutPicker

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
    qt_theme_source: QtThemeSource | None = None
    active_theme_source: ThemeSource
    if active.theme_source is None:
        qt_theme_source = QtThemeSource(application)
        active_theme_source = qt_theme_source
    else:
        active_theme_source = active.theme_source

    settings_path = (
        active.settings_path if active.settings_path is not None else default_settings_path()
    )
    view = QtTrayView()
    picker = QtTargetLayoutPicker()
    runtime = active.runtime_factory(
        services,
        DesktopHooks(
            settings_path=settings_path,
            notifier=view,
            target_picker=picker,
            platform=active.platform,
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
    try:
        wrong_layout_section = QtWrongLayoutSection(display_layout=runtime.display_layout)
        settings_window = QtSettingsWindow(sections=(wrong_layout_section,))

        presenter: TrayPresenter | None = None

        def sync_tray_hotkey(hotkey: Hotkey | None) -> None:
            if presenter is not None:
                presenter.set_active_hotkey(hotkey)

        wrong_layout_presenter = WrongLayoutSectionPresenter(
            view=wrong_layout_section,
            settings_store=runtime.settings_store,
            hotkey_rebinder=runtime.hotkey_controller,
            display_layout=runtime.display_layout,
            on_hotkey_changed=sync_tray_hotkey,
        )
        wrong_layout_section.bind_presenter(wrong_layout_presenter)
        settings_presenter = SettingsWindowPresenter(
            window=settings_window,
            sections=(wrong_layout_presenter,),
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
        view.set_quit_handler(presenter.request_quit)
        view.set_settings_handler(presenter.request_open_settings)
        view.set_history_handlers(
            HistoryHandlers(
                on_about_to_show=history_presenter.refresh,
                on_restore_original=history_presenter.restore_original,
                on_copy_original=history_presenter.copy_original,
                on_copy_fixed=history_presenter.copy_fixed,
            )
        )
        history_presenter.refresh()
        presenter.start()
        view.show()
        # Register the startup hotkey only after the tray icon is visible so any registration
        # conflict notification can be displayed by the platform tray.
        if runtime.hotkey_controller is not None:
            presenter.set_active_hotkey(runtime.hotkey_controller.start())
        logger.info("sahh-tray started")

        runner = active.run_loop if active.run_loop is not None else _exec_application
        return runner(application)
    finally:
        if native_filter is not None:
            application.removeNativeEventFilter(native_filter)
        runtime.close()
        if settings_window is not None:
            settings_window.close()
            settings_window.deleteLater()
        view.close()
        if qt_theme_source is not None:
            qt_theme_source.close()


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
