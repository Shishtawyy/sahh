"""Command-line interface."""

import argparse
import logging
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TextIO

from sahh.bootstrap import Services, build_services
from sahh.core.detection import MAX_CONFIDENCE, MIN_CONFIDENCE
from sahh.core.pack_registry import pack_data_files
from sahh.core.policy import DEFAULT_CONFIDENCE_THRESHOLD, apply_if_confident
from sahh.errors import PackSelectionError, SahhError, TextTransferError
from sahh.version import format_version_label

logger = logging.getLogger(__name__)

PROGRAM_NAME = "sahh"
REPAIR_FIXER_ID = "baked_repair"
ENCODING = "utf-8"
BYTE_ORDER_MARK = "\ufeff"
NAME_LANGUAGE = "en"
EXIT_OK = 0
EXIT_INVALID = 1
EXIT_USAGE = 2

ServicesFactory = Callable[[Sequence[Path]], Services]


@dataclass(frozen=True, slots=True)
class Streams:
    """Process streams, injected so the commands can run against in-memory buffers.

    Text is read and written as UTF-8 bytes, which keeps line endings intact and avoids the
    platform's console encoding on Windows.
    """

    input: BinaryIO
    output: BinaryIO
    errors: TextIO


Command = Callable[[argparse.Namespace, Streams, ServicesFactory], int]


def main() -> None:
    """Run the command line with the process arguments and streams, then exit."""
    streams = Streams(sys.stdin.buffer, sys.stdout.buffer, sys.stderr)
    status = run(sys.argv[1:], streams)
    streams.output.flush()
    sys.exit(status)


def run(
    argv: Sequence[str], streams: Streams, services_factory: ServicesFactory = build_services
) -> int:
    """Run one command.

    Args:
        argv: Arguments without the program name.
        streams: Streams to read text from and write results and diagnostics to.
        services_factory: Builds the registries from extra pack directories.

    Returns:
        The process exit status.
    """
    arguments = _parser().parse_args(argv)
    handler = logging.StreamHandler(streams.errors)
    handler.setFormatter(logging.Formatter("sahh: %(levelname)s: %(message)s"))
    package_logger = logging.getLogger("sahh")
    previous_level = package_logger.level
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.INFO if arguments.verbose else logging.WARNING)
    command: Command = arguments.command
    try:
        return command(arguments, streams, services_factory)
    except PackSelectionError as error:
        streams.errors.write(f"sahh: error: {error}; pass --pack\n")
        return EXIT_USAGE
    except SahhError as error:
        streams.errors.write(f"sahh: error: {error}\n")
        return EXIT_USAGE
    finally:
        package_logger.removeHandler(handler)
        package_logger.setLevel(previous_level)


def _repair(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    fixer = build(arguments.packs_dir).create_fixer(REPAIR_FIXER_ID, arguments.pack)
    marker, text = _split_byte_order_mark(_read_text(arguments.file, streams))
    threshold = MIN_CONFIDENCE if arguments.force else arguments.threshold
    outcome = apply_if_confident(fixer, text, threshold)
    detection = outcome.detection
    logger.info("confidence %.2f: %s", detection.confidence, detection.reason)
    if not outcome.applied and detection.confidence > MIN_CONFIDENCE:
        logger.warning(
            "text left unchanged: confidence %.2f is below the threshold %.2f",
            detection.confidence,
            threshold,
        )
    _write_text(marker + outcome.text, arguments.output, streams)
    return EXIT_OK


def _detect(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    fixer = build(arguments.packs_dir).create_fixer(REPAIR_FIXER_ID, arguments.pack)
    _, text = _split_byte_order_mark(_read_text(arguments.file, streams))
    detection = fixer.detect(text)
    report = f"confidence: {detection.confidence:.2f}\nreason: {detection.reason}\n"
    _write_text(report, arguments.output, streams)
    return EXIT_OK


def _list_packs(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    for pack in build(arguments.packs_dir).packs.packs:
        capabilities = ",".join(sorted(pack.capabilities))
        row = f"{pack.pack_id}\t{pack.name_in(NAME_LANGUAGE)}\t{pack.script.script_id}\t"
        streams.output.write(f"{row}{capabilities}\n".encode(ENCODING))
    return EXIT_OK


def _list_fixers(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    services = build(arguments.packs_dir)
    for fixer_id in services.fixers.fixer_ids:
        compatible = [
            pack.pack_id
            for pack in services.packs.packs
            if fixer_id in services.fixers.compatible_fixer_ids(pack)
        ]
        streams.output.write(f"{fixer_id}\t{','.join(compatible)}\n".encode(ENCODING))
    return EXIT_OK


def _validate_packs(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    directory: Path = arguments.directory
    problems = _pack_directory_problems(directory, build([*arguments.packs_dir, directory]))
    if problems:
        report = "\n".join(problems)
    else:
        count = len(pack_data_files(directory))
        noun = "data file" if count == 1 else "data files"
        report = f"{directory}: {count} {noun} checked, no problems found"
    streams.output.write(f"{report}\n".encode(ENCODING))
    return EXIT_INVALID if problems else EXIT_OK


def _pack_directory_problems(directory: Path, services: Services) -> list[str]:
    if not directory.is_dir():
        return [f"{directory}: not a directory"]
    if not pack_data_files(directory):
        return [f"{directory}: no scripts/*.toml or languages/*/pack.toml files found"]
    # Problems in built-in packs or in --packs-dir sources do not belong to this directory.
    return [
        f"{rejection.source}: {rejection.reason}"
        for rejection in services.packs.rejected
        if Path(rejection.source).is_relative_to(directory)
    ]


def _split_byte_order_mark(text: str) -> tuple[str, str]:
    # A leading byte order mark would move to the end of the first line when it is
    # reordered, so it is set aside and written back unchanged.
    if text.startswith(BYTE_ORDER_MARK):
        return BYTE_ORDER_MARK, text.removeprefix(BYTE_ORDER_MARK)
    return "", text


def _read_text(path: Path | None, streams: Streams) -> str:
    try:
        data = path.read_bytes() if path is not None else streams.input.read()
    except OSError as error:
        message = f"cannot read {path}: {error.strerror}"
        raise TextTransferError(message) from error
    try:
        return data.decode(ENCODING)
    except UnicodeDecodeError as error:
        message = f"input is not valid UTF-8 (byte {error.start})"
        raise TextTransferError(message) from error


def _write_text(text: str, path: Path | None, streams: Streams) -> None:
    data = text.encode(ENCODING)
    if path is None:
        streams.output.write(data)
        return
    try:
        path.write_bytes(data)
    except OSError as error:
        message = f"cannot write {path}: {error.strerror}"
        raise TextTransferError(message) from error


def _threshold(value: str) -> float:
    try:
        threshold = float(value)
    except ValueError as error:
        message = f"not a number: {value!r}"
        raise argparse.ArgumentTypeError(message) from error
    if math.isnan(threshold) or not MIN_CONFIDENCE <= threshold <= MAX_CONFIDENCE:
        message = f"must lie in [0, 1]: {value!r}"
        raise argparse.ArgumentTypeError(message)
    return threshold


class _VersionAction(argparse.Action):
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        _namespace: argparse.Namespace,
        _values: object,
        _option_string: str | None = None,
    ) -> None:
        sys.stdout.write(f"{format_version_label(parser.prog)}\n")
        parser.exit(EXIT_OK)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROGRAM_NAME,
        description="Repair right-to-left text broken by PDF extraction and copy and paste.",
    )
    parser.add_argument(
        "--version",
        action=_VersionAction,
        nargs=0,
        default=argparse.SUPPRESS,
        help="show program's version number and exit",
    )
    parser.add_argument(
        "--packs-dir",
        type=Path,
        action="append",
        default=[],
        metavar="DIR",
        help="extra language-pack directory; may be repeated, later ones take precedence",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="log detection details")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    _add_text_command(commands, "repair", _repair, "repair baked text read from FILE or stdin")
    strictness = commands.choices["repair"].add_mutually_exclusive_group()
    strictness.add_argument(
        "--threshold",
        type=_threshold,
        default=DEFAULT_CONFIDENCE_THRESHOLD,
        help=f"minimum detection confidence (default {DEFAULT_CONFIDENCE_THRESHOLD})",
    )
    strictness.add_argument(
        "--force", action="store_true", help="repair every line with evidence regardless"
    )
    _add_text_command(commands, "detect", _detect, "report how likely FILE or stdin is baked")
    _add_pack_commands(commands)
    _add_fixer_commands(commands)
    return parser


def _add_text_command(
    commands: "argparse._SubParsersAction[argparse.ArgumentParser]",
    name: str,
    handler: Command,
    summary: str,
) -> None:
    command = commands.add_parser(name, help=summary, description=summary)
    command.add_argument("file", nargs="?", type=Path, metavar="FILE", help="UTF-8 input")
    command.add_argument("--pack", metavar="ID", help="language pack (default: the only one)")
    command.add_argument(
        "-o", "--output", type=Path, metavar="FILE", help="write UTF-8 to FILE instead of stdout"
    )
    command.set_defaults(command=handler)


def _add_pack_commands(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    packs = commands.add_parser("packs", help="inspect language packs")
    pack_commands = packs.add_subparsers(required=True, metavar="COMMAND")
    pack_commands.add_parser("list", help="list loaded packs").set_defaults(command=_list_packs)
    validate = pack_commands.add_parser("validate", help="check a pack directory")
    validate.add_argument("directory", type=Path, metavar="DIR")
    validate.set_defaults(command=_validate_packs)


def _add_fixer_commands(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    fixers = commands.add_parser("fixers", help="inspect fixers")
    fixer_commands = fixers.add_subparsers(required=True, metavar="COMMAND")
    fixer_commands.add_parser("list", help="list fixers and the packs they work with").set_defaults(
        command=_list_fixers
    )
