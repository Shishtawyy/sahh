import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType

import pytest

from sahh.ui.logging_setup import (
    APP_DATA_DIR_NAME,
    LOG_BACKUP_COUNT,
    LOG_FILENAME,
    LOG_MAX_BYTES,
    configure_tray_logging,
    default_log_path,
)


def test_configure_tray_logging_writes_rotating_log_file_in_directory(tmp_path: Path) -> None:
    log_dir = tmp_path / "nested" / "logs"
    test_logger = logging.getLogger("sahh.test.logging_setup.file")
    previous_hook = sys.excepthook

    with configure_tray_logging(log_dir=log_dir, target_logger=test_logger) as handle:
        assert handle.path == log_dir / LOG_FILENAME
        assert isinstance(handle.handler, RotatingFileHandler)
        assert handle.handler.maxBytes == LOG_MAX_BYTES
        assert handle.handler.backupCount == LOG_BACKUP_COUNT
        test_logger.info("tray started")

    assert sys.excepthook is previous_hook
    content = (log_dir / LOG_FILENAME).read_text(encoding="utf-8")
    assert "INFO" in content
    assert "tray started" in content


def test_configure_tray_logging_logs_unhandled_exceptions_via_excepthook(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    forwarded: list[type[BaseException]] = []

    def previous_hook(
        exc_type: type[BaseException],
        _exc_value: BaseException,
        _exc_traceback: TracebackType | None,
    ) -> None:
        forwarded.append(exc_type)

    monkeypatch.setattr(sys, "excepthook", previous_hook)
    test_logger = logging.getLogger("sahh.test.logging_setup.hook")

    with configure_tray_logging(log_dir=tmp_path, target_logger=test_logger) as handle:
        sys.excepthook(RuntimeError, RuntimeError("unexpected failure"), None)
        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
        handle.close()
        handle.close()

    assert forwarded == [RuntimeError, KeyboardInterrupt]
    content = (tmp_path / LOG_FILENAME).read_text(encoding="utf-8")
    assert "unhandled exception" in content
    assert "unexpected failure" in content
    assert "KeyboardInterrupt" not in content


def test_default_log_path_appends_app_folder_when_missing(tmp_path: Path) -> None:
    assert default_log_path(str(tmp_path)) == tmp_path / APP_DATA_DIR_NAME / LOG_FILENAME
    already_named = tmp_path / APP_DATA_DIR_NAME
    assert default_log_path(str(already_named)) == already_named / LOG_FILENAME
    assert default_log_path("").name == LOG_FILENAME
    assert default_log_path().name == LOG_FILENAME
