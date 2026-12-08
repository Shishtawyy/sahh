"""Regenerate the PNG and ICO exports of the brand mark from its SVG sources.

Usage:
    uv run python -m tools.brand.export

Writes ``assets/brand/png/`` and ``assets/brand/ico/``. The sizes and sources follow
``docs/brand.md``: the application icon from ``sahh-icon.svg``, the tray icons from the compact
mark at 16 and 20 px and from the full mark at 24 px and above.
"""

import argparse
import io
import logging
from collections.abc import Iterable
from pathlib import Path, PurePosixPath

from PIL import Image

from tools.brand.ico import encode_ico
from tools.brand.raster import render
from tools.brand.svg import read_viewbox

ICON_SIZES = (16, 24, 32, 48, 64, 128, 256, 512, 1024)
APP_ICON_SIZES = (16, 20, 24, 32, 48, 256)
TRAY_COMPACT_SIZES = (16, 20)
TRAY_FULL_SIZES = (24, 32, 48)
TRAY_COLOURS = ("black", "white")
MARK_VARIANTS = ("light", "dark")
README_MARK_HEIGHT = 72
README_SCALE = 2
DEFAULT_BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"

_LOGGER = logging.getLogger(__name__)


def _png(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def _square_frames(svg: str, sizes: Iterable[int]) -> list[Image.Image]:
    return [render(svg, size, size) for size in sizes]


def _icon_pngs(icon: str) -> dict[PurePosixPath, bytes]:
    return {
        PurePosixPath(f"png/sahh-icon-{size}.png"): _png(render(icon, size, size))
        for size in ICON_SIZES
    }


def _mark_png(mark: str) -> bytes:
    box = read_viewbox(mark)
    height = README_MARK_HEIGHT * README_SCALE
    width = round(height * box.width / box.height)
    return _png(render(mark, width, height))


def _tray_ico(compact: str, full: str) -> bytes:
    frames = _square_frames(compact, TRAY_COMPACT_SIZES) + _square_frames(full, TRAY_FULL_SIZES)
    return encode_ico(frames)


def build_exports(brand_dir: Path) -> dict[PurePosixPath, bytes]:
    """Return every export keyed by its path relative to ``brand_dir``."""

    def source(name: str) -> str:
        return (brand_dir / name).read_text(encoding="utf-8")

    icon = source("sahh-icon.svg")
    exports = _icon_pngs(icon)
    for variant in MARK_VARIANTS:
        exports[PurePosixPath(f"png/sahh-mark-{variant}@{README_SCALE}x.png")] = _mark_png(
            source(f"sahh-mark-{variant}.svg")
        )
    exports[PurePosixPath("ico/sahh.ico")] = encode_ico(_square_frames(icon, APP_ICON_SIZES))
    for colour in TRAY_COLOURS:
        exports[PurePosixPath(f"ico/tray-{colour}.ico")] = _tray_ico(
            source(f"tray-compact-{colour}.svg"), source(f"tray-full-{colour}.svg")
        )
    return exports


def write_exports(brand_dir: Path) -> list[Path]:
    """Write every export under ``brand_dir`` and return the written paths."""
    written = []
    for relative, data in build_exports(brand_dir).items():
        path = brand_dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--brand-dir", type=Path, default=DEFAULT_BRAND_DIR)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path in write_exports(arguments.brand_dir):
        _LOGGER.info("wrote %s", path)


if __name__ == "__main__":
    main()
