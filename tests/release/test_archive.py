import tempfile
import zipfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.release.archive import ARCHIVE_TIMESTAMP, build_archive
from tools.release.errors import ReleaseError

ROOT_FOLDER = "Sahh"
# ZIP "version made by" host code for Unix, which the archive uses on every host.
UNIX_CREATE_SYSTEM = 3


def _bundle(directory: Path) -> Path:
    folder = directory / "sahh"
    (folder / "_internal" / "sahh" / "packs").mkdir(parents=True)
    (folder / "sahh-tray.exe").write_bytes(b"tray")
    (folder / "sahh.exe").write_bytes(b"cli")
    (folder / "_internal" / "sahh" / "packs" / "pack.toml").write_bytes(b"id = 'ar'\n")
    return folder


def test_the_archive_is_named_after_the_version(tmp_path: Path) -> None:
    archive = build_archive(_bundle(tmp_path), tmp_path / "out", "0.1.0")

    assert archive == tmp_path / "out" / "Sahh-0.1.0-windows-x64.zip"
    assert archive.is_file()


def test_everything_sits_under_one_product_folder(tmp_path: Path) -> None:
    archive = build_archive(_bundle(tmp_path), tmp_path / "out", "0.1.0")

    with zipfile.ZipFile(archive) as opened:
        assert opened.namelist() == [
            f"{ROOT_FOLDER}/_internal/sahh/packs/pack.toml",
            f"{ROOT_FOLDER}/sahh-tray.exe",
            f"{ROOT_FOLDER}/sahh.exe",
        ]
        assert opened.read(f"{ROOT_FOLDER}/sahh-tray.exe") == b"tray"
        assert opened.testzip() is None


def test_two_builds_of_the_same_folder_are_identical(tmp_path: Path) -> None:
    folder = _bundle(tmp_path)
    first = build_archive(folder, tmp_path / "first", "0.1.0").read_bytes()
    (folder / "sahh.exe").touch()
    second = build_archive(folder, tmp_path / "second", "0.1.0").read_bytes()

    assert first == second


def test_entries_carry_the_fixed_timestamp(tmp_path: Path) -> None:
    archive = build_archive(_bundle(tmp_path), tmp_path / "out", "0.1.0")

    with zipfile.ZipFile(archive) as opened:
        assert {info.date_time for info in opened.infolist()} == {ARCHIVE_TIMESTAMP}


def test_an_existing_archive_is_replaced(tmp_path: Path) -> None:
    folder = _bundle(tmp_path)
    build_archive(folder, tmp_path / "out", "0.1.0")
    (folder / "sahh.exe").write_bytes(b"changed")

    archive = build_archive(folder, tmp_path / "out", "0.1.0")

    with zipfile.ZipFile(archive) as opened:
        assert opened.read(f"{ROOT_FOLDER}/sahh.exe") == b"changed"


def test_a_missing_folder_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match="not a directory"):
        build_archive(tmp_path / "absent", tmp_path / "out", "0.1.0")


def test_an_empty_folder_is_reported(tmp_path: Path) -> None:
    (tmp_path / "empty").mkdir()

    with pytest.raises(ReleaseError, match="no files"):
        build_archive(tmp_path / "empty", tmp_path / "out", "0.1.0")


@given(
    contents=st.dictionaries(
        st.tuples(st.sampled_from(["a", "b", "c"]), st.from_regex(r"f[a-z]{1,6}", fullmatch=True)),
        st.binary(max_size=64),
        min_size=1,
        max_size=8,
    )
)
def test_every_file_comes_back_unchanged(contents: dict[tuple[str, str], bytes]) -> None:
    with tempfile.TemporaryDirectory() as work:
        folder = Path(work) / "sahh"
        for (directory, name), data in contents.items():
            (folder / directory).mkdir(parents=True, exist_ok=True)
            (folder / directory / name).write_bytes(data)

        archive = build_archive(folder, Path(work) / "out", "0.1.0")

        with zipfile.ZipFile(archive) as opened:
            restored = {
                tuple(name.removeprefix(f"{ROOT_FOLDER}/").split("/")): opened.read(name)
                for name in opened.namelist()
            }
    assert restored == contents


def test_entries_do_not_depend_on_the_host_operating_system(tmp_path: Path) -> None:
    archive = build_archive(_bundle(tmp_path), tmp_path / "out", "0.1.0")

    with zipfile.ZipFile(archive) as opened:
        systems = {info.create_system for info in opened.infolist()}

    assert systems == {UNIX_CREATE_SYSTEM}
