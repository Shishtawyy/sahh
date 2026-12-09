from pathlib import Path

import pytest

from sahh.errors import MissingAssetError
from sahh.ui.icons import app_icon_path, resolve_icon_dir, tray_icon_path
from sahh.ui.presenters.tray import TrayIconVariant


def test_resolves_committed_tray_and_app_icons() -> None:
    black = tray_icon_path(TrayIconVariant.BLACK)
    white = tray_icon_path(TrayIconVariant.WHITE)
    app_icon = app_icon_path()

    assert black.name == "tray-black.ico"
    assert black.is_file()
    assert white.name == "tray-white.ico"
    assert white.is_file()
    assert app_icon.name == "sahh.ico"
    assert app_icon.is_file()


def test_prefers_packaged_icon_directory_when_present(tmp_path: Path) -> None:
    packaged = tmp_path / "packaged"
    fallback = tmp_path / "fallback"
    packaged.mkdir()
    fallback.mkdir()
    assert resolve_icon_dir((packaged, fallback)) == packaged
    assert resolve_icon_dir((tmp_path / "missing", fallback)) == fallback


def test_raises_missing_asset_error_when_no_directory_or_file_exists(tmp_path: Path) -> None:
    with pytest.raises(MissingAssetError):
        resolve_icon_dir((tmp_path / "missing",))

    with pytest.raises(MissingAssetError, match=r"tray-black\.ico"):
        tray_icon_path(TrayIconVariant.BLACK, icon_dir=tmp_path)
