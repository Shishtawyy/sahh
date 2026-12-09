"""Installed package version lookup shared by the CLI and desktop UI."""

from importlib import metadata

DISTRIBUTION_NAME = "sahh"


def installed_version(distribution_name: str = DISTRIBUTION_NAME) -> str | None:
    """Return the installed version of ``distribution_name``, or ``None`` if unavailable."""
    try:
        return metadata.version(distribution_name)
    except metadata.PackageNotFoundError:
        return None


def format_version_label(name: str, distribution_name: str = DISTRIBUTION_NAME) -> str:
    """Format ``name`` with the installed version, or an unknown-version fallback."""
    version = installed_version(distribution_name)
    if version is None:
        return f"{name} (version unknown)"
    return f"{name} {version}"
