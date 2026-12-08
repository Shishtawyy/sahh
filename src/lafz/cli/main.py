"""Command-line interface."""

import argparse
import logging
import math
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TextIO

from lafz.bootstrap import Services, build_services
from lafz.core.detection import MAX_CONFIDENCE, MIN_CONFIDENCE
from lafz.core.fixer import Fixer
from lafz.core.policy import DEFAULT_CONFIDENCE_THRESHOLD, apply_if_confident
from lafz.errors import LafzError, PackSelectionError

logger = logging.getLogger(__name__)

REPAIR_FIXER_ID = "baked_repair"
ENCODING = "utf-8"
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


class _CommandError(Exception):
    """Failure to report as a usage error without a traceback."""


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
    handler.setFormatter(logging.Formatter("lafz: %(levelname)s: %(message)s"))
    package_logger = logging.getLogger("lafz")
    previous_level = package_logger.level
    package_logger.addHandler(handler)
    package_logger.setLevel(logging.INFO if arguments.verbose else logging.WARNING)
    command: Command = arguments.command
    try:
        return command(arguments, streams, services_factory)
    except (LafzError, _CommandError) as error:
        streams.errors.write(f"lafz: error: {error}\n")
        return EXIT_USAGE
    finally:
        package_logger.removeHandler(handler)
        package_logger.setLevel(previous_level)


def _repair(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    fixer = _create_repair_fixer(build(arguments.packs_dir), arguments.pack)
    text = _read_text(arguments.file, streams)
    threshold = MIN_CONFIDENCE if arguments.force else arguments.threshold
    outcome = apply_if_confident(fixer, text, threshold)
    logger.info("confidence %.2f: %s", outcome.detection.confidence, outcome.detection.reason)
    if not outcome.applied:
        logger.warning(
            "text left unchanged: confidence %.2f is below the threshold %.2f",
            outcome.detection.confidence,
            threshold,
        )
    streams.output.write(outcome.text.encode(ENCODING))
    return EXIT_OK


def _detect(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    fixer = _create_repair_fixer(build(arguments.packs_dir), arguments.pack)
    detection = fixer.detect(_read_text(arguments.file, streams))
    report = f"confidence: {detection.confidence:.2f}\nreason: {detection.reason}\n"
    streams.output.write(report.encode(ENCODING))
    return EXIT_OK


def _list_packs(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    for pack in build(arguments.packs_dir).packs.packs:
        capabilities = ",".join(sorted(pack.capabilities))
        row = f"{pack.pack_id}\t{pack.name_in(NAME_LANGUAGE)}\t{pack.script.script_id}\t"
        streams.output.write(f"{row}{capabilities}\n".encode(ENCODING))
    return EXIT_OK


def _validate_packs(arguments: argparse.Namespace, streams: Streams, build: ServicesFactory) -> int:
    rejected = build([*arguments.packs_dir, arguments.directory]).packs.rejected
    report = [f"{rejection.source}: {rejection.reason}" for rejection in rejected]
    if not report:
        report = [f"{arguments.directory}: no problems found"]
    streams.output.write(("\n".join(report) + "\n").encode(ENCODING))
    return EXIT_INVALID if rejected else EXIT_OK


def _create_repair_fixer(services: Services, pack_id: str | None) -> Fixer:
    try:
        return services.create_fixer(REPAIR_FIXER_ID, pack_id)
    except PackSelectionError as error:
        message = f"{error}; pass --pack"
        raise _CommandError(message) from error


def _read_text(path: Path | None, streams: Streams) -> str:
    try:
        data = path.read_bytes() if path is not None else streams.input.read()
    except OSError as error:
        message = f"cannot read {path}: {error.strerror}"
        raise _CommandError(message) from error
    try:
        return data.decode(ENCODING)
    except UnicodeDecodeError as error:
        message = f"input is not valid UTF-8 (byte {error.start})"
        raise _CommandError(message) from error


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


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lafz",
        description="Repair right-to-left text broken by PDF extraction and copy and paste.",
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
    repair = commands.choices["repair"]
    repair.add_argument(
        "--threshold",
        type=_threshold,
        default=DEFAULT_CONFIDENCE_THRESHOLD,
        help=f"minimum detection confidence (default {DEFAULT_CONFIDENCE_THRESHOLD})",
    )
    repair.add_argument(
        "--force", action="store_true", help="repair every line with evidence regardless"
    )
    _add_text_command(commands, "detect", _detect, "report how likely FILE or stdin is baked")
    _add_pack_commands(commands)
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
    command.set_defaults(command=handler)


def _add_pack_commands(commands: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    packs = commands.add_parser("packs", help="inspect language packs")
    pack_commands = packs.add_subparsers(required=True, metavar="COMMAND")
    pack_commands.add_parser("list", help="list loaded packs").set_defaults(command=_list_packs)
    validate = pack_commands.add_parser("validate", help="check a pack directory")
    validate.add_argument("directory", type=Path, metavar="DIR")
    validate.set_defaults(command=_validate_packs)
