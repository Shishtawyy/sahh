"""Package identity of the running process: present when Windows started it from an MSIX."""

from typing import Protocol


class PackageIdentityApi(Protocol):
    """Reads the identity Windows gives a process started from a package."""

    def current_package_full_name(self) -> str | None:
        """Return the full name of the package of this process, or ``None`` if it has none."""
        ...


def has_package_identity(api: PackageIdentityApi) -> bool:
    """Return whether the running process belongs to an installed package."""
    return bool(api.current_package_full_name())
