"""The Microsoft Store package: its identity, its manifest and the folder MakeAppx packs.

The identity values are the ones Partner Center reserved for Sahh; the package itself is
unsigned, since the Store signs it after certification (docs/adr/0025).
"""

import hashlib
import shutil
from pathlib import Path
from string import Template

from tools.release.errors import ReleaseError
from tools.release.version import REPOSITORY_ROOT

IDENTITY_NAME = "Shishtawy.Sahh"
PUBLISHER = "CN=9743A341-1F21-4640-B65C-5FCF540AF089"
PUBLISHER_DISPLAY_NAME = "Shishtawy"
STORE_ID = "9NZ1MNM1587S"
APP_EXECUTABLE = "sahh-tray.exe"
MANIFEST_NAME = "AppxManifest.xml"
MSIX_DIR = REPOSITORY_ROOT / "release" / "windows" / "msix"
MANIFEST_TEMPLATE = MSIX_DIR / MANIFEST_NAME
ASSET_DIR = MSIX_DIR / "Assets"
MANIFEST_ENCODING = "utf-8"
# The logos carry scale and target-size qualifiers; Windows maps the unqualified names of the
# manifest to them only through this index at the root of the package.
RESOURCE_INDEX_NAME = "resources.pri"
# Windows hashes the publisher to 64 bits, pads one zero bit and writes 13 groups of five bits
# in Crockford's base32 without I, L, O and U.
PUBLISHER_ID_ALPHABET = "0123456789abcdefghjkmnpqrstvwxyz"
PUBLISHER_HASH_BYTES = 8
PUBLISHER_ID_LENGTH = 13
BASE32_BITS = 5
BASE32_MASK = 0b11111


def render_manifest(version: str) -> str:
    """Return the package manifest for the four-part package ``version``."""
    template = Template(MANIFEST_TEMPLATE.read_text(encoding=MANIFEST_ENCODING))
    return template.substitute(version=version)


def publisher_id(publisher: str) -> str:
    """Return the publisher id Windows derives from the ``Publisher`` of a package identity."""
    digest = hashlib.sha256(publisher.encode("utf-16-le")).digest()[:PUBLISHER_HASH_BYTES]
    bits = int.from_bytes(digest, "big") << 1
    shift = BASE32_BITS * (PUBLISHER_ID_LENGTH - 1)
    return "".join(
        PUBLISHER_ID_ALPHABET[(bits >> (shift - BASE32_BITS * index)) & BASE32_MASK]
        for index in range(PUBLISHER_ID_LENGTH)
    )


def package_family_name() -> str:
    """Return the package family name, which names the folders Windows keeps for the package."""
    return f"{IDENTITY_NAME}_{publisher_id(PUBLISHER)}"


def build_layout(source: Path, layout: Path, version: str) -> None:
    """Write the folder MakeAppx packs: the build, the logos and the manifest.

    Args:
        source: The PyInstaller one-folder build.
        layout: An empty or missing folder to write into.
        version: The four-part package version.

    Raises:
        ReleaseError: If the build lacks the tray executable or ``layout`` holds files.
    """
    if not (source / APP_EXECUTABLE).is_file():
        message = f"{source} holds no {APP_EXECUTABLE}; build the application first"
        raise ReleaseError(message)
    _require_empty(layout)
    shutil.copytree(source, layout, dirs_exist_ok=True)
    shutil.copytree(ASSET_DIR, layout / ASSET_DIR.name, dirs_exist_ok=True)
    (layout / MANIFEST_NAME).write_text(
        render_manifest(version), encoding=MANIFEST_ENCODING, newline="\n"
    )


def write_resource_sources(layout: Path, output: Path) -> None:
    """Copy the manifest and the logos of ``layout`` into the folder MakePri indexes.

    MakePri reads every folder name of its project as a possible qualifier, and the
    PyInstaller build holds folders it was never meant to read; indexing a copy of the logos
    alone keeps the index to them, with the same paths as in the package.

    Args:
        layout: The folder written by ``build_layout``.
        output: An empty or missing folder to write into.

    Raises:
        ReleaseError: If ``layout`` has no manifest or ``output`` holds files.
    """
    manifest = layout / MANIFEST_NAME
    if not manifest.is_file():
        message = f"{layout} holds no {MANIFEST_NAME}; lay out the package first"
        raise ReleaseError(message)
    _require_empty(output)
    output.mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest, output / MANIFEST_NAME)
    shutil.copytree(layout / ASSET_DIR.name, output / ASSET_DIR.name)


def _require_empty(folder: Path) -> None:
    if folder.exists() and any(folder.iterdir()):
        message = f"{folder} is not empty; remove it or name a new folder"
        raise ReleaseError(message)
