"""Generate the visual assets of the MSIX package from the brand SVG sources.

Usage:
    uv run python -m tools.brand.msix

Writes ``release/windows/msix/Assets/``. Every logo the manifest names comes in the five scale
variants Windows picks from by display scaling. The app list icon also comes in target sizes for
the taskbar and Start: plated (the app icon with its navy plate) and unplated, light for dark
taskbars and dark for light ones, drawn like the tray icons (docs/brand.md, docs/adr/0025).
"""

import argparse
import logging
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from tools.brand.raster import encode_png, render

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_BRAND_DIR = ROOT / "assets" / "brand"
DEFAULT_ASSET_DIR = ROOT / "release" / "windows" / "msix" / "Assets"
SCALES = (100, 125, 150, 200, 400)
TARGET_SIZES = (16, 20, 24, 32, 48, 256)
# Below 24 px the full mark blurs; the tray draws the compact mark there too.
COMPACT_LIMIT = 20
PERCENT = 100
# The mark sits inside the tile with a margin; the manifest's navy BackgroundColor fills the rest.
SQUARE_MARK_FRACTION = 0.6
WIDE_MARK_FRACTION = 0.5

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Logo:
    """A logo the manifest names, by its size at scale 100 and how it is drawn."""

    name: str
    width: int
    height: int
    plated: bool
    mark_fraction: float = 1.0


LOGOS = (
    Logo("Square44x44Logo", 44, 44, plated=True),
    Logo("StoreLogo", 50, 50, plated=True),
    Logo("Square150x150Logo", 150, 150, plated=False, mark_fraction=SQUARE_MARK_FRACTION),
    Logo("SmallTile", 71, 71, plated=False, mark_fraction=SQUARE_MARK_FRACTION),
    Logo("LargeTile", 310, 310, plated=False, mark_fraction=SQUARE_MARK_FRACTION),
    Logo("Wide310x150Logo", 310, 150, plated=False, mark_fraction=WIDE_MARK_FRACTION),
    Logo("SplashScreen", 620, 300, plated=False, mark_fraction=WIDE_MARK_FRACTION),
)


def scaled(length: int, scale: int) -> int:
    """Return ``length`` at ``scale`` percent, rounding halves up as the published sizes do."""
    return (length * scale + PERCENT // 2) // PERCENT


def _centred(svg: str, width: int, height: int, fraction: float) -> Image.Image:
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    inner = render(svg, max(1, round(width * fraction)), max(1, round(height * fraction)))
    canvas.alpha_composite(inner, ((width - inner.width) // 2, (height - inner.height) // 2))
    return canvas


class _Sources:
    def __init__(self, brand_dir: Path) -> None:
        self._brand_dir = brand_dir

    def read(self, name: str) -> str:
        return (self._brand_dir / name).read_text(encoding="utf-8")

    def unplated(self, size: int, *, light_taskbar: bool) -> str:
        if size <= COMPACT_LIMIT:
            return self.read(f"tray-compact-{'black' if light_taskbar else 'white'}.svg")
        return self.read(f"sahh-mark-{'light' if light_taskbar else 'dark'}.svg")


def _logo(sources: _Sources, logo: Logo, scale: int) -> Image.Image:
    width, height = scaled(logo.width, scale), scaled(logo.height, scale)
    if logo.plated:
        return render(sources.read("sahh-icon.svg"), width, height)
    return _centred(sources.read("sahh-mark-dark.svg"), width, height, logo.mark_fraction)


def build_msix_assets(brand_dir: Path) -> dict[str, bytes]:
    """Return every asset, keyed by its file name, rendered from the SVGs in ``brand_dir``."""
    sources = _Sources(brand_dir)
    assets = {
        f"{logo.name}.scale-{scale}.png": encode_png(_logo(sources, logo, scale))
        for logo in LOGOS
        for scale in SCALES
    }
    icon = sources.read("sahh-icon.svg")
    for size in TARGET_SIZES:
        base = f"Square44x44Logo.targetsize-{size}"
        assets[f"{base}.png"] = encode_png(render(icon, size, size))
        assets[f"{base}_altform-unplated.png"] = encode_png(
            render(sources.unplated(size, light_taskbar=False), size, size)
        )
        assets[f"{base}_altform-lightunplated.png"] = encode_png(
            render(sources.unplated(size, light_taskbar=True), size, size)
        )
    return assets


def write_msix_assets(brand_dir: Path, asset_dir: Path) -> list[Path]:
    """Replace the PNG files in ``asset_dir`` with freshly generated ones; return their paths."""
    asset_dir.mkdir(parents=True, exist_ok=True)
    for stale in asset_dir.glob("*.png"):
        stale.unlink()
    written = []
    for name, data in build_msix_assets(brand_dir).items():
        path = asset_dir / name
        path.write_bytes(data)
        written.append(path)
    return written


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--brand-dir", type=Path, default=DEFAULT_BRAND_DIR)
    parser.add_argument("--asset-dir", type=Path, default=DEFAULT_ASSET_DIR)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for path in write_msix_assets(arguments.brand_dir, arguments.asset_dir):
        _LOGGER.info("wrote %s", path)


if __name__ == "__main__":
    main()
