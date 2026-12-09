"""Cross-platform single-instance lock using QLockFile without network sockets."""

import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType
from typing import Self

from PySide6.QtCore import QLockFile, QStandardPaths

LOCK_FILENAME = "sahh-tray.lock"


def default_lock_candidates(platform: str = sys.platform) -> tuple[str, ...]:
    """Return candidate directories for the per-user lock file on ``platform``."""
    temp_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.TempLocation)
    # Qt maps RuntimeLocation to the user's home folder on Windows, whereas TempLocation is
    # already per-user (%LOCALAPPDATA%\Temp). On POSIX, RuntimeLocation is $XDG_RUNTIME_DIR.
    if platform == "win32":
        return (temp_dir, tempfile.gettempdir())
    runtime_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation)
    return (runtime_dir, temp_dir, tempfile.gettempdir())


def default_lock_path(candidates: Sequence[str] | None = None) -> Path:
    """Return the per-user lock file path for ``sahh-tray``."""
    directories = candidates if candidates is not None else default_lock_candidates()
    for directory in directories:
        if directory:
            return Path(directory) / LOCK_FILENAME
    return Path(tempfile.gettempdir()) / LOCK_FILENAME


class SingleInstanceGuard:
    """Process-wide lock preventing duplicate tray instances."""

    def __init__(self, lock_path: Path | None = None) -> None:
        """Create a guard targeting ``lock_path`` (or the per-user default path)."""
        self._path = lock_path if lock_path is not None else default_lock_path()
        self._lock_file = QLockFile(str(self._path))
        # A tray session stays alive indefinitely, so locks never expire by age alone;
        # QLockFile still reclaims locks whose recorded PID is no longer running.
        self._lock_file.setStaleLockTime(0)
        self._acquired = False

    @property
    def path(self) -> Path:
        """Path of the underlying lock file."""
        return self._path

    @property
    def acquired(self) -> bool:
        """Whether this guard currently holds the lock."""
        return self._acquired

    def try_acquire(self) -> bool:
        """Attempt to acquire the instance lock without blocking."""
        if self._acquired:
            return True
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._acquired = self._lock_file.tryLock(0)
        return self._acquired

    def release(self) -> None:
        """Release the lock if held."""
        if self._acquired:
            self._lock_file.unlock()
            self._acquired = False

    def __enter__(self) -> Self:
        self.try_acquire()
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        self.release()
