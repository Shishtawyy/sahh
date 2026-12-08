from pathlib import Path

import pytest

from tools.brand.raster import ink_bounds, render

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


def test_ink_bounds_measures_the_drawing_in_user_units() -> None:
    bounds = ink_bounds(_source("tray-compact-black.svg"))

    assert bounds.x == pytest.approx(20, abs=1)
    assert bounds.y == pytest.approx(-800, abs=1)
    assert bounds.x + bounds.width == pytest.approx(989, abs=1)
    assert bounds.y + bounds.height == pytest.approx(201, abs=2)


def test_ink_bounds_accounts_for_pixel_rounding() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10.25 5">'
        '<rect x="8" y="4" width="2" height="1"/></svg>'
    )

    bounds = ink_bounds(svg)

    assert (bounds.x, bounds.y, bounds.width, bounds.height) == pytest.approx((8, 4, 2, 1), abs=0.3)
