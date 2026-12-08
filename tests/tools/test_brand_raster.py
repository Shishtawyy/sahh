from pathlib import Path

import pytest

from tools.brand.raster import render

BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
OPAQUE = 255


def _source(name: str) -> str:
    return (BRAND_DIR / name).read_text(encoding="utf-8")


def test_render_returns_rgba_of_the_requested_size() -> None:
    image = render(_source("sahh-icon.svg"), 48, 48)

    assert image.mode == "RGBA"
    assert image.size == (48, 48)


def test_render_paints_the_icon_background_in_navy() -> None:
    image = render(_source("sahh-icon.svg"), 64, 64)

    assert image.getpixel((32, 60)) == (0x1E, 0x2A, 0x5A, OPAQUE)


def test_render_leaves_the_rounded_corners_transparent() -> None:
    image = render(_source("sahh-icon.svg"), 64, 64)

    assert image.getchannel("A").getpixel((0, 0)) == 0


@pytest.mark.parametrize("name", ["tray-compact-black.svg", "tray-full-white.svg"])
def test_render_centres_a_non_square_source_in_a_square_canvas(name: str) -> None:
    image = render(_source(name), 256, 256)
    left, top, right, bottom = image.getchannel("A").getbbox() or (0, 0, 0, 0)

    assert abs((left + right) - 256) <= 2
    assert abs((top + bottom) - 256) <= 2
