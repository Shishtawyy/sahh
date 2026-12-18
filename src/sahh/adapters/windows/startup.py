"""The per-user Run entry that starts the application when the user signs in."""

from typing import Protocol

from sahh.errors import StartupRegistrationError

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
