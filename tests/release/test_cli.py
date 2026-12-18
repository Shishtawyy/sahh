import io
from pathlib import Path

import pytest

from tools.release.cli import EXIT_FAILURE, EXIT_OK, main
from tools.release.version import (
    installer_name,
    msix_name,
    msix_version,
    project_version,
    windows_file_version,
)


def _run(*argv: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    status = main(list(argv), out, err)
    return status, out.getvalue(), err.getvalue()


def test_version_prints_the_project_version() -> None:
    assert _run("version") == (EXIT_OK, f"{project_version()}\n", "")


def test_a_matching_tag_is_accepted() -> None:
    status, out, _ = _run("check-tag", f"v{project_version()}")

    assert (status, out) == (EXIT_OK, "")


def test_a_wrong_tag_fails_and_says_why() -> None:
    status, out, err = _run("check-tag", "v9.9.9")

    assert status == EXIT_FAILURE
    assert out == ""
    assert "v9.9.9" in err
    assert f"v{project_version()}" in err


def test_installer_name_prints_the_file_the_workflow_looks_for() -> None:
    assert _run("installer-name") == (EXIT_OK, f"{installer_name(project_version())}\n", "")


def test_file_version_prints_four_dotted_numbers() -> None:
    expected = ".".join(str(part) for part in windows_file_version(project_version()))

    assert _run("file-version") == (EXIT_OK, f"{expected}\n", "")


def test_checksums_are_written_to_the_named_file(tmp_path: Path) -> None:
    archive = tmp_path / "a.zip"
    archive.write_bytes(b"abc")
    target = tmp_path / "SHA256SUMS.txt"

    status, _, _ = _run("checksums", "-o", str(target), str(archive))

    assert status == EXIT_OK
    assert target.read_text(encoding="utf-8").endswith("  a.zip\n")


def test_checksums_of_a_missing_file_fail(tmp_path: Path) -> None:
    status, _, err = _run("checksums", "-o", str(tmp_path / "sums"), str(tmp_path / "absent.zip"))

    assert status == EXIT_FAILURE
    assert "absent.zip" in err


def test_a_command_is_required() -> None:
    with pytest.raises(SystemExit) as raised:
        _run()

    assert raised.value.code != EXIT_OK


def test_an_unwritable_checksum_target_is_reported_not_raised(tmp_path: Path) -> None:
    archive = tmp_path / "a.zip"
    archive.write_bytes(b"zip")

    target = tmp_path / "absent" / "SHA256SUMS.txt"

    status, _, err = _run("checksums", "-o", str(target), str(archive))

    assert status == EXIT_FAILURE
    assert err.startswith("release: error: ")


def test_msix_version_prints_the_package_version() -> None:
    assert _run("msix-version") == (EXIT_OK, f"{msix_version(project_version())}\n", "")


def test_msix_name_prints_the_package_the_workflow_uploads() -> None:
    assert _run("msix-name") == (EXIT_OK, f"{msix_name(project_version())}\n", "")
