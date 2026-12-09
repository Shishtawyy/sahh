"""File paths for brand icons bundled in wheels or read from a source checkout."""

from collections.abc import Sequence
from pathlib import Path

from sahh.errors import MissingAssetError
from sahh.ui.presenters.tray import TrayIconVariant

APP_ICON_FILENAME = "sahh.ico"
_TRAY_ICON_FILENAMES = {
    TrayIconVariant.BLACK: "tray-black.ico",
    TrayIconVariant.WHITE: "tray-white.ico",
}
_UI_ROOT = Path(__file__).resolve().parent
_DEFAULT_ICON_DIRS = (
    _UI_ROOT / "_ico",
    _UI_ROOT.parents[2] / "assets" / "brand" / "ico",
)


def resolve_icon_dir(candidates: Sequence[Path] = _DEFAULT_ICON_DIRS) -> Path:
    """Return the first existing icon directory from ``candidates``.

    Raises:
        MissingAssetError: If none of ``candidates`` exists as a directory.
    """
    for directory in candidates:
        if directory.is_dir():
            return directory
    searched = ", ".join(str(path) for path in candidates)
    message = f"icon asset directory not found (searched: {searched})"
    raise MissingAssetError(message)


def tray_icon_path(variant: TrayIconVariant, icon_dir: Path | None = None) -> Path:
    """Return the ``.ico`` file path for ``variant``."""
    return _require_icon(_TRAY_ICON_FILENAMES[variant], icon_dir)


def app_icon_path(icon_dir: Path | None = None) -> Path:
    """Return the ``.ico`` file path for the application icon."""
    return _require_icon(APP_ICON_FILENAME, icon_dir)


def _require_icon(filename: str, icon_dir: Path | None) -> Path:
    directory = icon_dir if icon_dir is not None else resolve_icon_dir()
    path = directory / filename
    if not path.is_file():
        message = f"missing icon asset: {path}"
        raise MissingAssetError(message)
    return path
