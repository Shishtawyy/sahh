"""Command line of the release tooling.

Usage:
    uv run python -m tools.release version
    uv run python -m tools.release check-tag TAG
    uv run python -m tools.release file-version
    uv run python -m tools.release installer-name
    uv run python -m tools.release msix-version
    uv run python -m tools.release msix-name
    uv run python -m tools.release msix-family-name
    uv run python -m tools.release msix-layout --source DIR --output DIR
    uv run python -m tools.release msix-resource-sources --layout DIR --output DIR
    uv run python -m tools.release checksums -o FILE FILE...
"""

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TextIO

from tools.release.checksums import checksum_lines
from tools.release.errors import ReleaseError
from tools.release.msix import build_layout, package_family_name, write_resource_sources
from tools.release.version import (
    check_tag,
    installer_name,
    msix_name,
    msix_version,
    project_version,
    windows_file_version,
)

EXIT_OK = 0
EXIT_FAILURE = 1
CHECKSUM_ENCODING = "utf-8"

Handler = Callable[[argparse.Namespace, TextIO], int]


def main(argv: Sequence[str], out: TextIO, err: TextIO) -> int:
    """Run one command and return the process exit status."""
    arguments = _parser().parse_args(argv)
    handler: Handler = arguments.handler
    try:
        return handler(arguments, out)
    except (ReleaseError, OSError) as error:
        err.write(f"release: error: {error}\n")
        return EXIT_FAILURE


def _version(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{project_version()}\n")
    return EXIT_OK


def _check_tag(arguments: argparse.Namespace, _out: TextIO) -> int:
    check_tag(arguments.tag, project_version())
    return EXIT_OK


def _file_version(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{'.'.join(str(part) for part in windows_file_version(project_version()))}\n")
    return EXIT_OK


def _installer_name(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{installer_name(project_version())}\n")
    return EXIT_OK


def _msix_version(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{msix_version(project_version())}\n")
    return EXIT_OK


def _msix_name(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{msix_name(project_version())}\n")
    return EXIT_OK


def _msix_family_name(_arguments: argparse.Namespace, out: TextIO) -> int:
    out.write(f"{package_family_name()}\n")
    return EXIT_OK


def _msix_layout(arguments: argparse.Namespace, out: TextIO) -> int:
    build_layout(arguments.source, arguments.output, msix_version(project_version()))
    out.write(f"{arguments.output}\n")
    return EXIT_OK


def _msix_resource_sources(arguments: argparse.Namespace, out: TextIO) -> int:
    write_resource_sources(arguments.layout, arguments.output)
    out.write(f"{arguments.output}\n")
    return EXIT_OK


def _checksums(arguments: argparse.Namespace, _out: TextIO) -> int:
    lines = checksum_lines(arguments.files)
    arguments.output.write_text(lines, encoding=CHECKSUM_ENCODING, newline="\n")
    return EXIT_OK


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m tools.release", description=__doc__)
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    commands.add_parser("version", help="print the project version").set_defaults(handler=_version)
    check = commands.add_parser("check-tag", help="fail unless TAG names the project version")
    check.add_argument("tag")
    check.set_defaults(handler=_check_tag)
    commands.add_parser("file-version", help="print the four-part file version").set_defaults(
        handler=_file_version
    )
    commands.add_parser("installer-name", help="print the installer file name").set_defaults(
        handler=_installer_name
    )
    commands.add_parser("msix-version", help="print the four-part package version").set_defaults(
        handler=_msix_version
    )
    commands.add_parser("msix-name", help="print the MSIX package file name").set_defaults(
        handler=_msix_name
    )
    commands.add_parser("msix-family-name", help="print the package family name").set_defaults(
        handler=_msix_family_name
    )
    layout = commands.add_parser("msix-layout", help="write the folder MakeAppx packs")
    layout.add_argument("--source", type=Path, required=True, help="the PyInstaller build")
    layout.add_argument("--output", type=Path, required=True, help="an empty or new folder")
    layout.set_defaults(handler=_msix_layout)
    resources = commands.add_parser(
        "msix-resource-sources", help="copy the manifest and logos MakePri indexes"
    )
    resources.add_argument("--layout", type=Path, required=True, help="the package layout")
    resources.add_argument("--output", type=Path, required=True, help="an empty or new folder")
    resources.set_defaults(handler=_msix_resource_sources)
    checksums = commands.add_parser("checksums", help="write SHA-256 checksums")
    checksums.add_argument("-o", "--output", type=Path, required=True)
    checksums.add_argument("files", nargs="+", type=Path)
    checksums.set_defaults(handler=_checksums)
    return parser
