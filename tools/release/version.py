"""The project version, read from the one place that defines it, and the names derived from it."""

import re
import tomllib
from pathlib import Path

from tools.release.errors import ReleaseError

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
PROJECT_FILE = REPOSITORY_ROOT / "pyproject.toml"
PRODUCT_NAME = "Sahh"
TAG_PREFIX = "v"
FILE_VERSION_PARTS = 4
_NUMERIC_VERSION = re.compile(r"\d+(?:\.\d+){0,3}")


def project_version(project_file: Path = PROJECT_FILE) -> str:
    """Return the version declared in ``project_file``.

    Raises:
        ReleaseError: If the file cannot be read or declares no version.
    """
    try:
        with project_file.open("rb") as stream:
            project = tomllib.load(stream).get("project", {})
    except OSError as error:
        message = f"cannot read {project_file}: {error.strerror}"
        raise ReleaseError(message) from error
    version = project.get("version")
    if not isinstance(version, str) or not version:
        message = f"{project_file} declares no project version"
        raise ReleaseError(message)
    return version


def release_tag(version: str) -> str:
    """Return the Git tag that releases ``version``."""
    return f"{TAG_PREFIX}{version}"


def installer_name(version: str) -> str:
    """Return the file name of the Windows installer of ``version``.

    The installer script names its output the same way; a test keeps the two equal.
    """
    return f"{PRODUCT_NAME}-{version}-setup.exe"


def check_tag(tag: str, version: str) -> None:
    """Fail unless ``tag`` is exactly the tag of ``version``.

    A mismatch means the tag was pushed before the version was raised, or the other way round,
    and the installer would carry a version its release page does not name.

    Raises:
        ReleaseError: If ``tag`` differs from ``release_tag(version)``.
    """
    expected = release_tag(version)
    if tag != expected:
        message = f"tag {tag!r} does not match project version {version}; expected {expected}"
        raise ReleaseError(message)


def windows_file_version(version: str) -> tuple[int, int, int, int]:
    """Return ``version`` as the four numbers of a Windows file version resource.

    Only the leading numeric components count: the resource cannot hold ``dev0`` or ``rc1``.

    Raises:
        ReleaseError: If ``version`` does not start with a number.
    """
    match = _NUMERIC_VERSION.match(version)
    if match is None:
        message = f"version {version!r} has no leading numeric part for a file version"
        raise ReleaseError(message)
    parts = [int(part) for part in match.group().split(".")]
    parts += [0] * (FILE_VERSION_PARTS - len(parts))
    first, second, third, fourth = parts
    return first, second, third, fourth
