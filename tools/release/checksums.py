"""SHA-256 checksums in the format of the ``sha256sum`` tool."""

import hashlib
from collections.abc import Sequence
from pathlib import Path

from tools.release.errors import ReleaseError

READ_CHUNK_BYTES = 1024 * 1024
SEPARATOR = "  "
DIGEST_LENGTH = 64


def checksum_lines(paths: Sequence[Path]) -> str:
    """Return one ``<digest>  <file name>`` line per file, in the order given.

    Raises:
        ReleaseError: If no file is given or one cannot be read.
    """
    if not paths:
        message = "no files to checksum"
        raise ReleaseError(message)
    return "".join(f"{_digest(path)}{SEPARATOR}{path.name}\n" for path in paths)


def parse_checksum_lines(text: str) -> dict[str, str]:
    """Return the digest of each file name listed in ``text``.

    Raises:
        ReleaseError: If a line is not ``<digest>  <file name>``.
    """
    digests: dict[str, str] = {}
    for number, line in enumerate(text.splitlines(), start=1):
        digest, separator, name = line.partition(SEPARATOR)
        if not separator or len(digest) != DIGEST_LENGTH or not name:
            message = f"checksum line {number} is malformed"
            raise ReleaseError(message)
        digests[name] = digest
    return digests


def _digest(path: Path) -> str:
    hasher = hashlib.sha256()
    try:
        with path.open("rb") as stream:
            while chunk := stream.read(READ_CHUNK_BYTES):
                hasher.update(chunk)
    except OSError as error:
        message = f"cannot read {path}: {error.strerror}"
        raise ReleaseError(message) from error
    return hasher.hexdigest()
