"""Checks of a built one-folder application, run against the folder named by SAHH_FROZEN_DIST.

The release workflow builds the application and sets the variable; without it the tests are
skipped, so an ordinary test run needs no build (docs/adr/0022).
"""

import io
import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import arabic_reshaper
import pytest
from bidi import get_display

from sahh.cli.main import Streams, run
from tools.release.version import PROJECT_FILE, REPOSITORY_ROOT, project_version

FROZEN_DIST_VARIABLE = "SAHH_FROZEN_DIST"
EXECUTABLE_SUFFIX = ".exe" if sys.platform == "win32" else ""
COMMAND_TIMEOUT_SECONDS = 120
TRAY_SETTLE_SECONDS = 10
TRAY_POLL_SECONDS = 0.5
PACKS_DIRECTORY = REPOSITORY_ROOT / "src" / "sahh" / "packs" / "languages"
ICON_SOURCE_DIRECTORY = REPOSITORY_ROOT / "assets" / "brand" / "ico"
NETWORK_LIBRARY_MARKERS = ("qt6network", "qtnetwork")
# Software OpenGL and the Direct3D shader compiler serve Qt Quick and OpenGL rendering, which a
# Qt Widgets application never loads; Qt's own translations are unused while the interface is
# English only (docs/adr/0026).
UNUSED_QT_FILE_MARKERS = ("opengl32sw", "d3dcompiler")
UNUSED_QT_FOLDERS = ("translations", "iconengines", "tls", "networkinformation")
ICO_PLUGIN_MARKER = "qico"
SENTENCE = "ذهب الطلاب إلى المكتبة لاستعارة الكتب"
BAKED = str(get_display(arabic_reshaper.reshape(SENTENCE)))

pytestmark = pytest.mark.skipif(
    FROZEN_DIST_VARIABLE not in os.environ,
    reason=f"set {FROZEN_DIST_VARIABLE} to a built one-folder application",
)


@pytest.fixture(scope="module")
def dist() -> Path:
    folder = Path(os.environ[FROZEN_DIST_VARIABLE])
    if not folder.is_dir():
        pytest.fail(f"{FROZEN_DIST_VARIABLE} names no directory: {folder}")
    return folder


def _executable(dist: Path, name: str) -> Path:
    path = dist / f"{name}{EXECUTABLE_SUFFIX}"
    if not path.is_file():
        pytest.fail(f"the build holds no {path.name}")
    return path


def _frozen(dist: Path, *arguments: str, stdin: bytes = b"") -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [str(_executable(dist, "sahh")), *arguments],
        input=stdin,
        capture_output=True,
        timeout=COMMAND_TIMEOUT_SECONDS,
        check=False,
    )


def _from_source(*arguments: str) -> bytes:
    output = io.BytesIO()
    status = run(list(arguments), Streams(io.BytesIO(), output, io.StringIO()))
    assert status == 0
    return output.getvalue()


def _entry_point_names(group: str) -> set[str]:
    with PROJECT_FILE.open("rb") as stream:
        project = tomllib.load(stream)["project"]
    return set(project["entry-points"][group])


def test_the_build_reports_the_project_version(dist: Path) -> None:
    result = _frozen(dist, "--version")

    assert result.returncode == 0
    assert result.stdout.decode().strip() == f"sahh {project_version()}"


def test_the_build_finds_every_built_in_language_pack(dist: Path) -> None:
    result = _frozen(dist, "packs", "list")
    expected = {path.name for path in PACKS_DIRECTORY.iterdir() if path.is_dir()}

    assert result.returncode == 0
    assert expected
    assert {line.split("\t")[0] for line in result.stdout.decode().splitlines()} == expected
    assert result.stdout == _from_source("packs", "list")


def test_the_build_finds_every_built_in_fixer(dist: Path) -> None:
    result = _frozen(dist, "fixers", "list")
    expected = _entry_point_names("sahh.fixers")

    assert result.returncode == 0
    assert expected
    assert {line.split("\t")[0] for line in result.stdout.decode().splitlines()} == expected
    assert result.stdout == _from_source("fixers", "list")


def test_the_build_loads_the_pack_data_it_repairs_with(dist: Path) -> None:
    result = _frozen(dist, "repair", stdin=BAKED.encode())

    assert result.returncode == 0
    assert result.stdout.decode() == SENTENCE


@pytest.mark.parametrize("name", ["sahh.ico", "tray-black.ico", "tray-white.ico"])
def test_the_build_carries_the_icons_the_tray_loads(dist: Path, name: str) -> None:
    bundled = [path for path in dist.rglob(name) if path.parent.name == "_ico"]

    assert len(bundled) == 1
    assert bundled[0].read_bytes() == (ICON_SOURCE_DIRECTORY / name).read_bytes()


def test_the_build_carries_no_qt_network_library(dist: Path) -> None:
    # Dangling links count: a link to a removed library is still a leftover of it.
    names = [path.name.lower() for path in dist.rglob("*") if path.is_file() or path.is_symlink()]

    assert not [name for name in names if any(marker in name for marker in NETWORK_LIBRARY_MARKERS)]


def _qt_files(dist: Path) -> list[Path]:
    return [
        path
        for path in dist.rglob("*")
        if (path.is_file() or path.is_symlink()) and "pyside6" in (p.lower() for p in path.parts)
    ]


def test_the_build_leaves_out_qt_files_a_widgets_application_never_loads(dist: Path) -> None:
    files = _qt_files(dist)

    leftovers = [
        path
        for path in files
        if any(marker in path.name.lower() for marker in UNUSED_QT_FILE_MARKERS)
        or any(folder in (part.lower() for part in path.parts) for folder in UNUSED_QT_FOLDERS)
    ]
    assert leftovers == []


def test_the_build_keeps_only_the_ico_image_format_the_tray_icons_need(dist: Path) -> None:
    image_formats = [path for path in _qt_files(dist) if path.parent.name == "imageformats"]

    assert image_formats
    assert all(ICO_PLUGIN_MARKER in path.name.lower() for path in image_formats)


def test_the_build_holds_both_executables(dist: Path) -> None:
    names = {_executable(dist, name).name for name in ("sahh-tray", "sahh")}

    assert names == {f"sahh-tray{EXECUTABLE_SUFFIX}", f"sahh{EXECUTABLE_SUFFIX}"}


@pytest.mark.skipif(sys.platform != "win32", reason="the tray needs a Windows desktop session")
def test_the_tray_application_keeps_running_after_it_starts(dist: Path) -> None:
    with subprocess.Popen([str(_executable(dist, "sahh-tray"))]) as tray:
        deadline = time.monotonic() + TRAY_SETTLE_SECONDS
        while time.monotonic() < deadline and tray.poll() is None:
            time.sleep(TRAY_POLL_SECONDS)
        still_running = tray.poll() is None
        if still_running:
            tray.terminate()
        tray.wait(timeout=COMMAND_TIMEOUT_SECONDS)

    assert still_running, f"sahh-tray exited with status {tray.returncode}"
