import io
import zipfile
from pathlib import Path

import pytest

from tools.release.cli import EXIT_FAILURE, EXIT_OK, main
from tools.release.version import archive_name, project_version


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


def test_package_prints_the_archive_path(tmp_path: Path) -> None:
    folder = tmp_path / "sahh"
    folder.mkdir()
    (folder / "sahh.exe").write_bytes(b"cli")

    status, out, _ = _run("package", str(folder), str(tmp_path / "out"))

    archive = tmp_path / "out" / archive_name(project_version())
    assert (status, out) == (EXIT_OK, f"{archive}\n")
    assert zipfile.is_zipfile(archive)


def test_package_of_a_missing_folder_fails(tmp_path: Path) -> None:
    status, _, err = _run("package", str(tmp_path / "absent"), str(tmp_path / "out"))

    assert status == EXIT_FAILURE
    assert "not a directory" in err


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


def test_an_unwritable_archive_directory_is_reported_not_raised(tmp_path: Path) -> None:
    folder = tmp_path / "bundle"
    folder.mkdir()
    (folder / "sahh.exe").write_bytes(b"cli")
    blocker = tmp_path / "blocker"
    blocker.write_bytes(b"a file where a directory is needed")

    status, _, err = _run("package", str(folder), str(blocker / "out"))

    assert status == EXIT_FAILURE
    assert err.startswith("release: error: ")
