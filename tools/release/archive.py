"""Zip a built one-folder application for download."""

import shutil
import zipfile
from pathlib import Path

from tools.release.errors import ReleaseError
from tools.release.version import PRODUCT_NAME, archive_name

# The earliest time a zip entry can carry. A fixed value makes two archives of the same files
# identical, so a rebuilt release can be compared with the one it replaces.
ARCHIVE_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
COPY_CHUNK_BYTES = 1024 * 1024
FILE_MODE = 0o644
ATTRIBUTE_SHIFT = 16
# The ZIP host code for Unix. The default follows the build host, and the mode bits above mean
# something else under a different code, so a Windows and a Linux build would differ.
UNIX_CREATE_SYSTEM = 3


def build_archive(folder: Path, output_dir: Path, version: str) -> Path:
    """Zip ``folder`` as ``Sahh-<version>-windows-x64.zip`` in ``output_dir``.

    Every entry sits under one folder named after the product. Extracting never scatters files
    over the destination, and the folder does not repeat the archive's name, which Explorer's
    "Extract All" already uses for the destination folder.

    Args:
        folder: The one-folder build to archive.
        output_dir: Directory that receives the archive; created if missing.
        version: Project version the archive is named after.

    Returns:
        The path of the archive.

    Raises:
        ReleaseError: If ``folder`` is not a directory or holds no files.
    """
    if not folder.is_dir():
        message = f"{folder} is not a directory"
        raise ReleaseError(message)
    files = sorted(path for path in folder.rglob("*") if path.is_file())
    if not files:
        message = f"{folder} holds no files to archive"
        raise ReleaseError(message)
    output_dir.mkdir(parents=True, exist_ok=True)
    archive = output_dir / archive_name(version)
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as target:
        for path in files:
            _add_file(target, path, f"{PRODUCT_NAME}/{path.relative_to(folder).as_posix()}")
    return archive


def _add_file(target: zipfile.ZipFile, path: Path, entry_name: str) -> None:
    info = zipfile.ZipInfo(entry_name, ARCHIVE_TIMESTAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.create_system = UNIX_CREATE_SYSTEM
    info.external_attr = FILE_MODE << ATTRIBUTE_SHIFT
    info.file_size = path.stat().st_size
    # Streaming keeps the largest Qt libraries out of memory.
    with path.open("rb") as source, target.open(info, "w") as destination:
        shutil.copyfileobj(source, destination, COPY_CHUNK_BYTES)
