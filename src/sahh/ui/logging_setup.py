"""Rotating file logging and uncaught-exception capture for the GUI entry point."""

import logging
import sys
import tempfile
from collections.abc import Callable
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType
from typing import Self

from PySide6.QtCore import QStandardPaths

APP_DATA_DIR_NAME = "Sahh"
LOG_FILENAME = "sahh-tray.log"
LOG_MAX_BYTES = 1_048_576
LOG_BACKUP_COUNT = 3
LOG_ENCODING = "utf-8"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
PACKAGE_LOGGER_NAME = "sahh"

ExceptHook = Callable[[type[BaseException], BaseException, TracebackType | None], object]


def default_log_path(base_dir: str | None = None) -> Path:
    """Return the rotating log file path under the per-user application data directory."""
    raw = (
        base_dir
        if base_dir is not None
        else QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)
    )
    directory = Path(raw) if raw else Path(tempfile.gettempdir())
    # Before QApplication sets applicationName, Qt returns the parent local-data folder
    # without the product directory; append it so logs stay grouped under Sahh.
    if directory.name.lower() != APP_DATA_DIR_NAME.lower():
        directory = directory / APP_DATA_DIR_NAME
    return directory / LOG_FILENAME


class TrayLoggingHandle:
    """Installed rotating log handler and ``sys.excepthook`` wrapper."""

    def __init__(
        self,
        path: Path,
        target_logger: logging.Logger,
        handler: RotatingFileHandler,
        previous_level: int,
        previous_excepthook: ExceptHook,
    ) -> None:
        self._path = path
        self._logger = target_logger
        self._handler = handler
        self._previous_level = previous_level
        self._previous_excepthook = previous_excepthook
        self._closed = False

    @property
    def path(self) -> Path:
        """Path to the active rotating log file."""
        return self._path

    @property
    def handler(self) -> RotatingFileHandler:
        """Attached ``RotatingFileHandler`` instance."""
        return self._handler

    def close(self) -> None:
        """Detach and close the file handler and restore ``sys.excepthook``."""
        if self._closed:
            return
        self._closed = True
        sys.excepthook = self._previous_excepthook
        self._logger.removeHandler(self._handler)
        self._logger.setLevel(self._previous_level)
        self._handler.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.close()


def configure_tray_logging(
    log_dir: Path | None = None,
    *,
    target_logger: logging.Logger | None = None,
) -> TrayLoggingHandle:
    """Attach a rotating file handler and install ``sys.excepthook`` for ``sahh-tray``."""
    path = (log_dir / LOG_FILENAME) if log_dir is not None else default_log_path()
    path.parent.mkdir(parents=True, exist_ok=True)

    handler = RotatingFileHandler(
        path,
        maxBytes=LOG_MAX_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding=LOG_ENCODING,
    )
    handler.setFormatter(logging.Formatter(LOG_FORMAT))

    active_logger = (
        target_logger if target_logger is not None else logging.getLogger(PACKAGE_LOGGER_NAME)
    )
    previous_level = active_logger.level
    active_logger.addHandler(handler)
    active_logger.setLevel(logging.INFO)

    previous_hook = sys.excepthook

    def log_unhandled_exception(
        exc_type: type[BaseException],
        exc_value: BaseException,
        exc_traceback: TracebackType | None,
    ) -> None:
        if not issubclass(exc_type, KeyboardInterrupt):
            active_logger.critical(
                "unhandled exception", exc_info=(exc_type, exc_value, exc_traceback)
            )
            handler.flush()
        previous_hook(exc_type, exc_value, exc_traceback)

    sys.excepthook = log_unhandled_exception
    return TrayLoggingHandle(
        path=path,
        target_logger=active_logger,
        handler=handler,
        previous_level=previous_level,
        previous_excepthook=previous_hook,
    )
