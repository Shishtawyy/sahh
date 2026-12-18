from pathlib import Path
from xml.etree import ElementTree

import pytest

from sahh.adapters.windows.startup import STARTUP_TASK_ID
from tools.release.errors import ReleaseError
from tools.release.msix import (
    APP_EXECUTABLE,
    ASSET_DIR,
    IDENTITY_NAME,
    MANIFEST_NAME,
    PUBLISHER,
    PUBLISHER_DISPLAY_NAME,
    RESOURCE_INDEX_NAME,
    STORE_ID,
    build_layout,
    package_family_name,
    publisher_id,
    render_manifest,
    write_resource_sources,
)
from tools.release.version import msix_version, project_version

FOUNDATION = "http://schemas.microsoft.com/appx/manifest/foundation/windows10"
UAP = "http://schemas.microsoft.com/appx/manifest/uap/windows10"
DESKTOP = "http://schemas.microsoft.com/appx/manifest/desktop/windows10"
RESCAP = "http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
NS = {"f": FOUNDATION, "uap": UAP, "desktop": DESKTOP, "rescap": RESCAP}
LOGO_ATTRIBUTES = (
    "Square150x150Logo",
    "Square44x44Logo",
    "Wide310x150Logo",
    "Square71x71Logo",
    "Square310x310Logo",
    "Image",
)


@pytest.fixture(scope="module")
def manifest() -> ElementTree.Element:
    return ElementTree.fromstring(render_manifest("0.1.0.0"))  # noqa: S314


def _one(root: ElementTree.Element, path: str) -> ElementTree.Element:
    found = root.findall(path, NS)
    assert len(found) == 1, path
    return found[0]


def test_the_identity_is_the_one_the_store_reserved(manifest: ElementTree.Element) -> None:
    identity = _one(manifest, "f:Identity")

    assert identity.get("Name") == "Shishtawy.Sahh" == IDENTITY_NAME
    assert identity.get("Publisher") == "CN=9743A341-1F21-4640-B65C-5FCF540AF089" == PUBLISHER
    assert identity.get("ProcessorArchitecture") == "x64"
    assert _one(manifest, "f:Properties/f:PublisherDisplayName").text == "Shishtawy"
    assert PUBLISHER_DISPLAY_NAME == "Shishtawy"
    assert STORE_ID == "9NZ1MNM1587S"


def test_the_version_is_the_one_given(manifest: ElementTree.Element) -> None:
    assert _one(manifest, "f:Identity").get("Version") == "0.1.0.0"


def test_the_project_version_renders_with_a_zero_fourth_part() -> None:
    root = ElementTree.fromstring(render_manifest(msix_version(project_version())))  # noqa: S314

    assert _one(root, "f:Identity").get("Version", "").endswith(".0")


def test_the_application_is_a_full_trust_desktop_app_named_sahh(
    manifest: ElementTree.Element,
) -> None:
    application = _one(manifest, "f:Applications/f:Application")

    assert application.get("Executable") == APP_EXECUTABLE == "sahh-tray.exe"
    assert application.get("EntryPoint") == "Windows.FullTrustApplication"
    assert _one(manifest, "f:Properties/f:DisplayName").text == "Sahh"
    assert _one(application, "uap:VisualElements").get("DisplayName") == "Sahh"
    capability = _one(manifest, "f:Capabilities/rescap:Capability")
    assert capability.get("Name") == "runFullTrust"


def test_the_package_targets_desktop_windows_from_1903(manifest: ElementTree.Element) -> None:
    family = _one(manifest, "f:Dependencies/f:TargetDeviceFamily")

    assert family.get("Name") == "Windows.Desktop"
    assert family.get("MinVersion") == "10.0.18362.0"


def test_the_startup_task_is_the_one_the_application_drives(
    manifest: ElementTree.Element,
) -> None:
    extension = _one(manifest, "f:Applications/f:Application/f:Extensions/desktop:Extension")
    task = _one(extension, "desktop:StartupTask")

    assert extension.get("Category") == "windows.startupTask"
    assert extension.get("Executable") == APP_EXECUTABLE
    assert task.get("TaskId") == STARTUP_TASK_ID
    # Sahh enables the task itself when Start with Windows is on (docs/adr/0025).
    assert task.get("Enabled") == "false"


def test_every_logo_names_generated_assets(manifest: ElementTree.Element) -> None:
    referenced = {
        value
        for element in manifest.iter()
        for attribute, value in element.attrib.items()
        if attribute in LOGO_ATTRIBUTES or element.tag == f"{{{FOUNDATION}}}Logo"
    }
    referenced.add(_one(manifest, "f:Properties/f:Logo").text or "")

    assert len(referenced) == 7
    for reference in referenced:
        relative = Path(*reference.split("\\"))
        assert relative.parent == Path("Assets"), reference
        assert (ASSET_DIR / f"{relative.stem}.scale-100.png").is_file(), reference


def test_the_publisher_id_follows_the_windows_hash() -> None:
    microsoft = "CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US"

    assert publisher_id(microsoft) == "8wekyb3d8bbwe"


def test_the_family_name_joins_the_name_and_the_publisher_id() -> None:
    assert package_family_name() == "Shishtawy.Sahh_he0xfcvnwrxk6"


def _build(directory: Path) -> Path:
    source = directory / "sahh"
    (source / "_internal").mkdir(parents=True)
    (source / APP_EXECUTABLE).write_bytes(b"MZ tray")
    (source / "sahh.exe").write_bytes(b"MZ cli")
    (source / "_internal" / "base_library.zip").write_bytes(b"PK")
    return source


def test_the_layout_holds_the_build_the_assets_and_the_manifest(tmp_path: Path) -> None:
    source = _build(tmp_path)
    layout = tmp_path / "layout"

    build_layout(source, layout, "0.1.0.0")

    assert (layout / APP_EXECUTABLE).read_bytes() == b"MZ tray"
    assert (layout / "_internal" / "base_library.zip").is_file()
    assert (layout / "Assets" / "StoreLogo.scale-100.png").is_file()
    manifest = ElementTree.fromstring((layout / MANIFEST_NAME).read_bytes())  # noqa: S314
    assert _one(manifest, "f:Identity").get("Version") == "0.1.0.0"


def test_a_build_without_the_tray_executable_is_refused(tmp_path: Path) -> None:
    source = _build(tmp_path)
    (source / APP_EXECUTABLE).unlink()

    with pytest.raises(ReleaseError, match=APP_EXECUTABLE):
        build_layout(source, tmp_path / "layout", "0.1.0.0")


def test_a_layout_folder_that_is_not_empty_is_refused(tmp_path: Path) -> None:
    source = _build(tmp_path)
    layout = tmp_path / "layout"
    layout.mkdir()
    (layout / "left-over.txt").write_text("old", encoding="utf-8")

    with pytest.raises(ReleaseError, match="not empty"):
        build_layout(source, layout, "0.1.0.0")


def test_the_resource_index_is_named_as_windows_looks_it_up() -> None:
    assert RESOURCE_INDEX_NAME == "resources.pri"


def test_the_resource_sources_are_the_manifest_and_the_logos_only(tmp_path: Path) -> None:
    layout = tmp_path / "layout"
    build_layout(_build(tmp_path), layout, "0.1.0.0")
    sources = tmp_path / "resources"

    write_resource_sources(layout, sources)

    assert sorted(path.name for path in sources.iterdir()) == sorted(["Assets", MANIFEST_NAME])
    assert (sources / MANIFEST_NAME).read_bytes() == (layout / MANIFEST_NAME).read_bytes()
    assert sorted(path.name for path in (sources / "Assets").iterdir()) == sorted(
        path.name for path in ASSET_DIR.iterdir()
    )


def test_resource_sources_need_a_layout_with_a_manifest(tmp_path: Path) -> None:
    with pytest.raises(ReleaseError, match=MANIFEST_NAME):
        write_resource_sources(tmp_path / "layout", tmp_path / "resources")


def test_a_resource_sources_folder_that_is_not_empty_is_refused(tmp_path: Path) -> None:
    layout = tmp_path / "layout"
    build_layout(_build(tmp_path), layout, "0.1.0.0")
    sources = tmp_path / "resources"
    sources.mkdir()
    (sources / "left-over.txt").write_text("old", encoding="utf-8")

    with pytest.raises(ReleaseError, match="not empty"):
        write_resource_sources(layout, sources)
