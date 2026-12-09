"""Entry point and application wiring for the ``sahh-tray`` desktop shell."""

import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from sahh.bootstrap import build_services
from sahh.ui.icons import app_icon_path
from sahh.ui.presenters.tray import PRODUCT_NAME, ThemeSource, TrayPresenter
from sahh.ui.qt import QtThemeSource, QtTrayView
from sahh.ui.single_instance import SingleInstanceGuard

logger = logging.getLogger(__name__)

EXIT_OK = 0


def main() -> None:
    """Start the single-instance system tray application and exit with its status."""
    sys.exit(run_tray(sys.argv))


def run_tray(
    argv: Sequence[str] = (),
    *,
    lock_path: Path | None = None,
    theme_source: ThemeSource | None = None,
    run_loop: Callable[[QApplication], int] | None = None,
) -> int:
    """Run one tray session, or return 0 immediately if an instance is already running."""
    guard = SingleInstanceGuard(lock_path)
    if not guard.try_acquire():
        logger.info("another sahh-tray instance holds %s; exiting", guard.path)
        return EXIT_OK

    try:
        application = obtain_application(argv)
        # A tray application stays alive with no top-level window open.
        application.setQuitOnLastWindowClosed(False)
        application.setApplicationName(PRODUCT_NAME)
        application.setWindowIcon(QIcon(str(app_icon_path())))
        build_services()

        qt_theme_source: QtThemeSource | None = None
        active_theme_source: ThemeSource
        if theme_source is None:
            qt_theme_source = QtThemeSource(application)
            active_theme_source = qt_theme_source
        else:
            active_theme_source = theme_source

        view = QtTrayView()
        try:
            presenter = TrayPresenter(
                view=view,
                theme_source=active_theme_source,
                on_quit=application.quit,
            )
            view.set_quit_handler(presenter.request_quit)
            presenter.start()
            view.show()

            runner = run_loop if run_loop is not None else _exec_application
            return runner(application)
        finally:
            view.close()
            if qt_theme_source is not None:
                qt_theme_source.close()
    finally:
        guard.release()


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
