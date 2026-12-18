"""The entries that start the application when the user signs in.

An installed copy uses a value of the per-user Run key. A copy started from the MSIX package
uses the StartupTask its manifest declares: the registry writes of a packaged process go to a
private per-package hive, so a Run value it wrote would never reach Windows (docs/adr/0025).
"""

import threading
from collections.abc import Callable
from enum import IntEnum
from typing import Protocol

from sahh.core.startup import StartupService, launch_command
from sahh.errors import StartupBlockedError, StartupRegistrationError

# The value lives under HKCU\Software\Microsoft\Windows\CurrentVersion\Run, which Windows reads
# at sign-in without administrator rights. The installer's uninstaller deletes the same name.
RUN_VALUE_NAME = "Sahh"
READ = "read"
WRITE = "write"
DELETE = "delete"


class RunKeyApi(Protocol):
    """Reads and writes values of the current user's Run key.

    Methods raise ``OSError`` when the registry refuses; a missing value is not an error.
    """

    def read_value(self, name: str) -> str | None:
        """Return the string value ``name``, or ``None`` if it is not there."""
        ...

    def write_value(self, name: str, data: str) -> None:
        """Create or replace the string value ``name``."""
        ...

    def delete_value(self, name: str) -> None:
        """Delete the value ``name``; nothing happens if it is missing."""
        ...


def _failure(action: str, error: OSError) -> StartupRegistrationError:
    message = f"cannot {action} the sign-in entry: {error}"
    return StartupRegistrationError(message)


class WindowsStartupRegistry:
    """``StartupRegistry`` over a value of the current user's Run key."""

    def __init__(self, api: RunKeyApi) -> None:
        """Create a registry backed by ``api``."""
        self._api = api

    def command(self) -> str | None:
        """Return the stored command line, or ``None`` if there is no entry."""
        try:
            return self._api.read_value(RUN_VALUE_NAME)
        except OSError as error:
            raise _failure(READ, error) from error

    def set_command(self, command: str) -> None:
        """Create or replace the entry so that it runs ``command``."""
        try:
            self._api.write_value(RUN_VALUE_NAME, command)
        except OSError as error:
            raise _failure(WRITE, error) from error

    def remove(self) -> None:
        """Delete the entry; nothing happens if there is none."""
        try:
            self._api.delete_value(RUN_VALUE_NAME)
        except OSError as error:
            raise _failure(DELETE, error) from error


# The TaskId of the desktop:StartupTask in release/windows/msix/AppxManifest.xml.
STARTUP_TASK_ID = "SahhStartup"
ENABLE = "enable"
DISABLE = "disable"
READ_STATE = "read the state of"
TURNED_OFF_BY_USER = (
    "Start with Windows was turned off in Task Manager or in Settings, Apps, Startup; "
    "turn Sahh on there"
)
TURNED_OFF_BY_POLICY = "Start with Windows is turned off by a policy on this device"
TURNED_ON_BY_POLICY = "Start with Windows is turned on by a policy on this device"


class StartupTaskState(IntEnum):
    """States of a StartupTask, with the values of ``Windows.ApplicationModel.StartupTaskState``."""

    DISABLED = 0
    DISABLED_BY_USER = 1
    ENABLED = 2
    DISABLED_BY_POLICY = 3
    ENABLED_BY_POLICY = 4


_ENABLED_STATES = frozenset({StartupTaskState.ENABLED, StartupTaskState.ENABLED_BY_POLICY})
WORKER_THREAD_NAME = "sahh-startup-task"


def startup_task_state(value: int) -> StartupTaskState:
    """Return the state Windows reported as ``value``.

    Raises:
        OSError: If ``value`` is not a state this version knows, so that a state added by a
            later Windows reads as a failed call rather than ending the program.
    """
    try:
        return StartupTaskState(value)
    except ValueError as error:
        message = f"unknown startup task state {value}"
        raise OSError(message) from error


def call_in_worker(work: Callable[[], int], *, timeout_seconds: float) -> int:
    """Run ``work`` on a short-lived daemon thread and return its result.

    Every failure reaches the caller as ``OSError``, the one error the StartupTask port names:
    the work loads a native runtime whose errors are not all ``OSError``, and an error the
    caller did not expect would end the tray at start.

    Raises:
        OSError: If ``work`` raises; an ``OSError`` unchanged, anything else chained to one.
        TimeoutError: If ``work`` does not finish within ``timeout_seconds``.
    """
    results: list[int] = []
    failures: list[OSError] = []

    def run() -> None:
        try:
            results.append(work())
        except OSError as error:
            failures.append(error)
        except Exception as error:  # noqa: BLE001 - re-raised on the calling thread below.
            failure = OSError(str(error))
            failure.__cause__ = error
            failures.append(failure)

    worker = threading.Thread(target=run, name=WORKER_THREAD_NAME, daemon=True)
    worker.start()
    worker.join(timeout_seconds)
    if worker.is_alive():
        message = f"the startup task did not answer within {timeout_seconds} s"
        raise TimeoutError(message)
    if failures:
        raise failures[0]
    return results[0]


class StartupTaskApi(Protocol):
    """The StartupTask of the running package.

    Methods raise ``OSError`` when Windows refuses, for example without package identity.
    """

    def state(self) -> StartupTaskState:
        """Return the current state of the task."""
        ...

    def request_enable(self) -> StartupTaskState:
        """Ask Windows to enable the task and return the state it is in afterwards."""
        ...

    def disable(self) -> None:
        """Disable the task."""
        ...


def _task_failure(action: str, error: OSError) -> StartupRegistrationError:
    message = f"cannot {action} the startup task: {error}"
    return StartupRegistrationError(message)


class PackagedStartupRegistry:
    """``StartupRegistry`` over the StartupTask of the MSIX package.

    The manifest names the executable, so the command of this entry is the task id: it reads
    back as the id while the task is enabled.
    """

    def __init__(self, api: StartupTaskApi) -> None:
        """Create a registry backed by ``api``."""
        self._api = api

    def command(self) -> str | None:
        """Return the task id while the task is enabled, otherwise ``None``."""
        return STARTUP_TASK_ID if self._state() in _ENABLED_STATES else None

    def set_command(self, command: str) -> None:
        """Enable the task; ``command`` is the task id and is not stored anywhere.

        Raises:
            StartupBlockedError: If the user or a policy turned the task off; Windows keeps
                that choice, and only the user can change it, in Task Manager or Settings.
            StartupRegistrationError: If Windows refuses the call or leaves the task off.
        """
        del command
        try:
            state = self._api.request_enable()
        except OSError as error:
            raise _task_failure(ENABLE, error) from error
        if state == StartupTaskState.DISABLED_BY_USER:
            raise StartupBlockedError(TURNED_OFF_BY_USER)
        if state == StartupTaskState.DISABLED_BY_POLICY:
            raise StartupBlockedError(TURNED_OFF_BY_POLICY)
        if state not in _ENABLED_STATES:
            message = f"Windows left the startup task off (state {state.name})"
            raise StartupRegistrationError(message)

    def remove(self) -> None:
        """Disable the task; nothing happens if it is not enabled.

        Raises:
            StartupBlockedError: If a policy keeps the task enabled.
            StartupRegistrationError: If Windows refuses the call.
        """
        state = self._state()
        if state == StartupTaskState.ENABLED_BY_POLICY:
            raise StartupBlockedError(TURNED_ON_BY_POLICY)
        if state != StartupTaskState.ENABLED:
            return
        try:
            self._api.disable()
        except OSError as error:
            raise _task_failure(DISABLE, error) from error

    def _state(self) -> StartupTaskState:
        try:
            return self._api.state()
        except OSError as error:
            raise _task_failure(READ_STATE, error) from error


def select_startup(
    *,
    packaged: bool,
    run_key: RunKeyApi,
    startup_task: Callable[[], StartupTaskApi],
    executable: str,
    frozen: bool,
) -> StartupService:
    """Return the startup service for how the running copy was installed.

    Args:
        packaged: Whether the process has package identity (it was started from the MSIX).
        run_key: The per-user Run key, used by a copy the installer put on disk.
        startup_task: Builds the StartupTask binding; only called for a packaged process.
        executable: Path of the running executable.
        frozen: Whether the process is a PyInstaller build rather than a run from source.
    """
    if packaged:
        return StartupService(PackagedStartupRegistry(startup_task()), STARTUP_TASK_ID)
    return StartupService(
        WindowsStartupRegistry(run_key), launch_command(executable, frozen=frozen)
    )
