import hashlib
import tempfile
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tools.release.checksums import checksum_lines, parse_checksum_lines
from tools.release.errors import ReleaseError

ABC_DIGEST = "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_a_line_holds_the_digest_and_the_file_name(tmp_path: Path) -> None:
    path = tmp_path / "Sahh-0.1.0-windows-x64.zip"
    path.write_bytes(b"abc")

    assert checksum_lines([path]) == f"{ABC_DIGEST}  Sahh-0.1.0-windows-x64.zip\n"


def test_each_file_has_its_own_line_in_the_given_order(tmp_path: Path) -> None:
    first, second = tmp_path / "b.zip", tmp_path / "a.zip"
    first.write_bytes(b"abc")
    second.write_bytes(b"")

    lines = checksum_lines([first, second]).splitlines()

    assert [line.split("  ")[1] for line in lines] == ["b.zip", "a.zip"]
    assert lines[1].startswith(hashlib.sha256(b"").hexdigest())


def test_a_missing_file_is_reported(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match=r"absent\.zip"):
        checksum_lines([tmp_path / "absent.zip"])


def test_no_files_are_reported() -> None:
    with pytest.raises(ReleaseError, match="no files"):
        checksum_lines([])


def test_malformed_lines_are_rejected() -> None:
    with pytest.raises(ReleaseError, match="line 1"):
        parse_checksum_lines("not a checksum line\n")


@given(
    st.dictionaries(st.from_regex(r"f[a-z0-9._-]{1,12}", fullmatch=True), st.binary(max_size=64))
)
def test_the_lines_read_back_as_the_digests_of_the_contents(contents: dict[str, bytes]) -> None:
    if not contents:
        return
    with tempfile.TemporaryDirectory() as work:
        paths = []
        for name, data in contents.items():
            path = Path(work) / name
            path.write_bytes(data)
            paths.append(path)

        parsed = parse_checksum_lines(checksum_lines(paths))

    assert parsed == {name: hashlib.sha256(data).hexdigest() for name, data in contents.items()}
