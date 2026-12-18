"""Start the application at sign-in, kept consistent with the running executable."""

import logging

from sahh.core.ports import StartupRegistry

logger = logging.getLogger(__name__)


def launch_command(executable: str, *, frozen: bool) -> str | None:
    """Return the quoted command that starts ``executable``, or ``None`` outside a packaged run.

    A source checkout runs under the Python interpreter, whose path would start an empty
    interpreter at sign-in, so only a packaged build has a command of its own.
    """
    if not frozen or not executable:
        return None
    return f'"{executable}"'


class StartupService:
    """Applies the Start with Windows setting to the sign-in entry.

    The stored command is compared with the running executable on every call, so an installed
    copy that was moved or reinstalled repairs its own entry at the next start.
    """

    def __init__(self, registry: StartupRegistry, command: str | None) -> None:
        """Create a service writing ``command`` to ``registry``.

        Args:
            registry: The sign-in entry of the current user.
            command: The command line of the running executable, or ``None`` if the running
                program cannot be registered.
        """
        self._registry = registry
        self._command = command

    @property
    def available(self) -> bool:
        """Whether an entry for the running program can be written."""
        return self._command is not None

    def apply(self, *, enabled: bool) -> None:
        """Make the sign-in entry match ``enabled``, writing only when it differs.

        Raises:
            StartupRegistrationError: If the entry cannot be read or changed.
        """
        stored = self._registry.command()
        if enabled:
            self._enable(stored)
        elif stored is not None:
            self._registry.remove()
            logger.info("removed the sign-in entry")

    def _enable(self, stored: str | None) -> None:
        if self._command is None:
            logger.debug("not a packaged run; the sign-in entry is left alone")
            return
        if stored != self._command:
            self._registry.set_command(self._command)
            logger.info("wrote the sign-in entry")
