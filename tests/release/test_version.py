from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.version import installed_version
from tools.release.errors import ReleaseError
from tools.release.version import (
    PROJECT_FILE,
    check_tag,
    installer_name,
    msix_name,
    msix_version,
    project_version,
    release_tag,
    windows_file_version,
)

PYPROJECT = PROJECT_FILE.read_text(encoding="utf-8")


def _write_project(directory: Path, version_line: str) -> Path:
    path = directory / "pyproject.toml"
    path.write_text(f'[project]\nname = "sahh"\n{version_line}\n', encoding="utf-8")
    return path


def test_the_version_comes_from_the_project_file(tmp_path: Path) -> None:
    assert project_version(_write_project(tmp_path, 'version = "2.3.4"')) == "2.3.4"


def test_a_project_file_without_a_version_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="version"):
        project_version(_write_project(tmp_path, ""))


def test_a_missing_project_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match=r"pyproject\.toml"):
        project_version(tmp_path / "pyproject.toml")


def test_the_installed_metadata_matches_the_project_file() -> None:
    assert installed_version() == project_version()


def test_the_first_release_is_zero_one_zero() -> None:
    assert project_version() == "0.1.0"


def test_the_version_is_written_once() -> None:
    assert PYPROJECT.count(f'version = "{project_version()}"') == 1
    assert 'dynamic = ["version"]' not in PYPROJECT


def test_the_tag_and_the_installer_follow_the_version() -> None:
    assert release_tag("0.1.0") == "v0.1.0"
    assert installer_name("0.1.0") == "Sahh-0.1.0-setup.exe"


def test_a_matching_tag_passes() -> None:
    check_tag("v0.1.0", "0.1.0")


@pytest.mark.parametrize("tag", ["v0.1.1", "0.1.0", "v0.1.0-rc1", "v0.1", "refs/tags/v0.1.0", ""])
def test_a_tag_that_does_not_name_the_version_is_rejected(tag: str) -> None:
    with pytest.raises(ReleaseError, match=r"v0\.1\.0"):
        check_tag(tag, "0.1.0")


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.1.0", (0, 1, 0, 0)),
        ("1.2", (1, 2, 0, 0)),
        ("1.2.3.4", (1, 2, 3, 4)),
        ("0.1.0.dev0", (0, 1, 0, 0)),
        ("2.0.0rc1", (2, 0, 0, 0)),
    ],
)
def test_the_windows_file_version_has_four_numeric_parts(
    version: str, expected: tuple[int, int, int, int]
) -> None:
    assert windows_file_version(version) == expected


@pytest.mark.parametrize("version", ["", "dev", "v1.0"])
def test_a_version_without_a_leading_number_is_rejected(version: str) -> None:
    with pytest.raises(ReleaseError, match="numeric"):
        windows_file_version(version)


@pytest.mark.parametrize(
    ("version", "expected"),
    [
        ("0.1.0", "0.1.0.0"),
        ("1.2", "1.2.0.0"),
        ("0.2.0.dev0", "0.2.0.0"),
        ("65535.65535.65535", "65535.65535.65535.0"),
    ],
)
def test_the_package_version_has_four_parts_ending_in_zero(version: str, expected: str) -> None:
    assert msix_version(version) == expected


def test_the_store_reserves_the_fourth_part() -> None:
    with pytest.raises(ReleaseError, match="fourth"):
        msix_version("1.2.3.4")


def test_a_package_version_part_above_sixteen_bits_is_rejected() -> None:
    with pytest.raises(ReleaseError, match="65535"):
        msix_version("1.65536.0")


@given(st.tuples(*(st.integers(0, 65535) for _ in range(3))))
def test_every_three_part_version_maps_to_itself_and_a_zero(parts: tuple[int, int, int]) -> None:
    version = ".".join(str(part) for part in parts)

    assert msix_version(version) == f"{version}.0"


def test_the_package_is_named_after_the_project_version() -> None:
    assert msix_name("0.1.0") == "Sahh-0.1.0.msix"
