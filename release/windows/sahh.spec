# PyInstaller specification of the Windows application (docs/adr/0022).
#
# Build from the repository root:
#   uv run --group release pyinstaller --noconfirm --clean release/windows/sahh.spec
#
# The result is dist/sahh/: the windowed sahh-tray.exe and the console sahh.exe beside one
# _internal folder. A windowed executable has no standard output, so the console one is what a
# script can ask for the version, the packs and the fixers.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

SPEC_DIRECTORY = Path(SPECPATH)
ROOT = SPEC_DIRECTORY.parents[1]
sys.path.insert(0, str(ROOT))

from tools.release.version import PRODUCT_NAME, project_version, windows_file_version  # noqa: E402

ICON_DIRECTORY = ROOT / "assets" / "brand" / "ico"
APP_ICON = ICON_DIRECTORY / "sahh.ico"
# sahh.ui.icons reads the icons from sahh/ui/_ico beside the modules, as in a wheel.
ICON_DESTINATION = "sahh/ui/_ico"
COLLECT_NAME = "sahh"
LANGUAGE_AND_CODEPAGE = "040904B0"  # US English, Unicode

# Qt modules the application never imports. QtNetwork stays out on principle (ADR 0007).
UNUSED_QT_MODULES = [
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtOpenGLWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.QtQuickWidgets",
    "PySide6.QtSvg",
    "PySide6.QtSvgWidgets",
]

# Qt plugins that load the Qt network library and that the application never uses: the TUIO
# touch input plugin and the VNC platform plugin. Without them the library is not bundled either.
UNUSED_QT_BINARIES = ("qt6network", "qtuiotouchplugin", "qvnc")

if not APP_ICON.is_file():
    raise SystemExit(f"missing application icon: {APP_ICON}")

version = project_version()


def build_version_resource():
    # The resource is written only on Windows, where pefile, which its module imports, is
    # installed; elsewhere the build runs for checks and ignores it.
    if sys.platform != "win32":
        return None
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    file_version = windows_file_version(version)
    return VSVersionInfo(
        ffi=FixedFileInfo(filevers=file_version, prodvers=file_version),
        kids=[
            StringFileInfo(
                [
                    StringTable(
                        LANGUAGE_AND_CODEPAGE,
                        [
                            StringStruct("CompanyName", PRODUCT_NAME),
                            StringStruct("FileDescription", "Sahh: offline repair of Arabic text"),
                            StringStruct("FileVersion", version),
                            StringStruct("InternalName", COLLECT_NAME),
                            StringStruct("LegalCopyright", "MIT License"),
                            StringStruct("ProductName", PRODUCT_NAME),
                            StringStruct("ProductVersion", version),
                        ],
                    )
                ]
            ),
            VarFileInfo([VarStruct("Translation", [0x0409, 0x04B0])]),
        ],
    )


version_resource = build_version_resource()

# The fixers and the language packs are found through entry points at run time, which an import
# scan cannot see: the distribution metadata carries the entry points, collect_submodules the
# plugin modules and collect_data_files the pack data the plugins read.
shared = {
    "pathex": [str(ROOT / "src")],
    "hiddenimports": collect_submodules("sahh"),
    "datas": [  # codespell:ignore datas
        *copy_metadata("sahh"),
        *collect_data_files("sahh"),
        (str(ICON_DIRECTORY), ICON_DESTINATION),
    ],
    "excludes": UNUSED_QT_MODULES,
}
tray_analysis = Analysis([str(SPEC_DIRECTORY / "entry_tray.py")], **shared)
cli_analysis = Analysis([str(SPEC_DIRECTORY / "entry_cli.py")], **shared)


def without_unused(entries):
    return [
        entry
        for entry in entries
        if not any(marker in entry[0].lower() for marker in UNUSED_QT_BINARIES)
    ]


# Symlinks to a library, which PyInstaller adds on POSIX hosts, sit with the data entries.
for analysis in (tray_analysis, cli_analysis):
    analysis.binaries = without_unused(analysis.binaries)
    analysis.datas = without_unused(analysis.datas)  # codespell:ignore datas
MERGE(
    (tray_analysis, "entry_tray", "sahh-tray"),
    (cli_analysis, "entry_cli", "sahh"),
)

# UPX stays off in every stage: packed executables are what antivirus products flag most.
tray_executable = EXE(
    PYZ(tray_analysis.pure),
    tray_analysis.scripts,
    [],
    exclude_binaries=True,
    name="sahh-tray",
    console=False,
    icon=str(APP_ICON),
    version=version_resource,
    upx=False,
)
cli_executable = EXE(
    PYZ(cli_analysis.pure),
    cli_analysis.scripts,
    [],
    exclude_binaries=True,
    name="sahh",
    console=True,
    icon=str(APP_ICON),
    version=version_resource,
    upx=False,
)
COLLECT(
    tray_executable,
    tray_analysis.binaries,
    tray_analysis.datas,  # codespell:ignore datas
    cli_executable,
    cli_analysis.binaries,
    cli_analysis.datas,  # codespell:ignore datas
    name=COLLECT_NAME,
    upx=False,
)
