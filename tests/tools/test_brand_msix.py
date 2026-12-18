import io
from pathlib import Path

import pytest
from PIL import Image, ImageChops

from tools.brand.msix import (
    DEFAULT_ASSET_DIR,
    SCALES,
    TARGET_SIZES,
    build_msix_assets,
    scaled,
)

BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
PIXEL_TOLERANCE = 1
# Sizes at scale 100, from the Windows app icon and tile guidance.
BASE_SIZES = {
    "Square44x44Logo": (44, 44),
    "Square150x150Logo": (150, 150),
    "Wide310x150Logo": (310, 150),
    "SmallTile": (71, 71),
    "LargeTile": (310, 310),
    "StoreLogo": (50, 50),
    "SplashScreen": (620, 300),
}
NAVY = (0x1E, 0x2A, 0x5A)


@pytest.fixture(scope="module")
def assets() -> dict[str, bytes]:
    return build_msix_assets(BRAND_DIR)


def _image(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGBA")


def test_scaling_rounds_half_up_like_the_published_sizes() -> None:
    assert scaled(71, 150) == 107
    assert scaled(310, 125) == 388
    assert scaled(44, 125) == 55


def test_every_logo_has_every_scale(assets: dict[str, bytes]) -> None:
    for name, (width, height) in BASE_SIZES.items():
        for scale in SCALES:
            image = _image(assets[f"{name}.scale-{scale}.png"])
            assert image.size == (scaled(width, scale), scaled(height, scale)), name


def test_the_app_list_icon_has_plated_and_unplated_target_sizes(
    assets: dict[str, bytes],
) -> None:
    for size in TARGET_SIZES:
        for suffix in ("", "_altform-unplated", "_altform-lightunplated"):
            image = _image(assets[f"Square44x44Logo.targetsize-{size}{suffix}.png"])
            assert image.size == (size, size)


def test_plated_icons_fill_their_square_and_unplated_ones_do_not(
    assets: dict[str, bytes],
) -> None:
    plated = _image(assets["Square44x44Logo.targetsize-48.png"])
    unplated = _image(assets["Square44x44Logo.targetsize-48_altform-unplated.png"])

    assert plated.crop((24, 2, 25, 3)).tobytes()[:3] == bytes(NAVY)
    assert unplated.getchannel("A").getpixel((0, 0)) == 0


def test_unplated_icons_are_light_for_dark_taskbars_and_dark_for_light_ones(
    assets: dict[str, bytes],
) -> None:
    def mean_ink(name: str) -> float:
        data = _image(assets[name]).tobytes()
        pixels = (data[index : index + 4] for index in range(0, len(data), 4))
        inked = [pixel for pixel in pixels if pixel[3] == 255]
        return sum(sum(pixel[:3]) for pixel in inked) / (3 * len(inked))

    for size in (16, 32):
        assert mean_ink(f"Square44x44Logo.targetsize-{size}_altform-unplated.png") > 160
        assert mean_ink(f"Square44x44Logo.targetsize-{size}_altform-lightunplated.png") < 120


def test_the_committed_assets_are_the_generated_ones(assets: dict[str, bytes]) -> None:
    committed = {path.name: path.read_bytes() for path in DEFAULT_ASSET_DIR.glob("*.png")}

    assert sorted(committed) == sorted(assets)
    for name, data in assets.items():
        difference = ImageChops.difference(_image(data), _image(committed[name]))
        assert max(difference.tobytes()) <= PIXEL_TOLERANCE, name
