import re
from pathlib import Path, PureWindowsPath

import pytest

from sahh.adapters.windows.startup import RUN_VALUE_NAME
from tools.release.version import REPOSITORY_ROOT, installer_name

WINDOWS_DIRECTORY = REPOSITORY_ROOT / "release" / "windows"
SCRIPT = WINDOWS_DIRECTORY / "sahh.iss"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


@pytest.fixture(scope="module")
def script() -> str:
    return SCRIPT.read_text(encoding="utf-8")


def _setting(script: str, name: str) -> str:
    match = re.search(rf"^{name}=(.*)$", script, re.MULTILINE)
    assert match is not None, f"{name} is not set"
    return match.group(1).strip()


def test_the_installer_needs_no_administrator_rights(script: str) -> None:
    assert _setting(script, "PrivilegesRequired") == "lowest"
    assert "PrivilegesRequiredOverridesAllowed" not in script


def test_the_application_goes_to_the_per_user_programs_folder(script: str) -> None:
    assert _setting(script, "DefaultDirName") == r"{localappdata}\Programs\Sahh"


def test_the_installer_is_named_like_the_release_tooling_expects(script: str) -> None:
    pattern = _setting(script, "OutputBaseFilename")

    assert pattern.replace("{#AppVersion}", "0.1.0") + ".exe" == installer_name("0.1.0")


def test_the_apps_list_shows_the_icon_the_publisher_and_the_version(script: str) -> None:
    assert _setting(script, "UninstallDisplayIcon") == "{app}\\{#AppExeName}"
    assert _setting(script, "AppPublisher") == "Shishtawyy"
    assert _setting(script, "AppVersion") == "{#AppVersion}"
    assert _setting(script, "VersionInfoVersion") == "{#AppFileVersion}"


def test_the_setup_icon_is_the_application_icon(script: str) -> None:
    icon = WINDOWS_DIRECTORY.joinpath(*PureWindowsPath(_setting(script, "SetupIconFile")).parts)

    assert icon.resolve() == Path(REPOSITORY_ROOT / "assets" / "brand" / "ico" / "sahh.ico")
    assert icon.is_file()


def test_the_start_menu_gets_a_shortcut_to_the_tray_application(script: str) -> None:
    assert re.search(
        r'^Name: "\{autoprograms\}\\Sahh"; Filename: "\{app\}\\\{#AppExeName\}"',
        script,
        re.MULTILINE,
    )
    assert "DisableProgramGroupPage=yes" in script


def test_the_whole_build_folder_is_installed(script: str) -> None:
    assert re.search(
        r'^Source: "\{#SourceDir\}\\\*"; DestDir: "\{app\}"; Flags: .*recursesubdirs',
        script,
        re.MULTILINE,
    )


def test_a_running_sahh_is_stopped_before_installing_and_before_uninstalling(script: str) -> None:
    assert "taskkill.exe" in script
    assert "{#AppExeName}" in script
    assert "function PrepareToInstall" in script
    assert "function InitializeUninstall" in script


def test_the_uninstaller_removes_the_startup_entry_the_application_writes(script: str) -> None:
    assert f'#define RunValueName "{RUN_VALUE_NAME}"' in script
    assert f'#define RunKey "{RUN_KEY}"' in script
    assert "RegDeleteValue(HKCU, '{#RunKey}', '{#RunValueName}')" in script


def test_the_script_refuses_to_compile_without_its_inputs(script: str) -> None:
    for name in ("AppVersion", "AppFileVersion", "SourceDir"):
        assert f"#ifndef {name}" in script


def test_an_installation_can_start_sahh_but_never_silently(script: str) -> None:
    run = re.search(r"^\[Run\]\n(?P<body>.*?)(?:\n\[|\Z)", script, re.MULTILINE | re.DOTALL)

    assert run is not None
    assert "postinstall" in run.group("body")
    assert "skipifsilent" in run.group("body")


def test_the_apps_list_names_the_application_without_a_version(script: str) -> None:
    # The smoke test expects DisplayName "Sahh"; the version has its own column.
    assert re.search(r"^UninstallDisplayName=\{#AppName\}$", script, re.MULTILINE)
