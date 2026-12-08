import io
from pathlib import Path, PurePosixPath

import pytest
from PIL import IcoImagePlugin, Image, ImageChops

from tools.brand.export import (
    APP_ICON_SIZES,
    ICON_SIZES,
    README_MARK_HEIGHT,
    TRAY_COMPACT_SIZES,
    TRAY_FULL_SIZES,
    build_exports,
)

BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
# PNG compression and float rounding may differ between platforms; one step per channel is
# invisible and still catches a changed source or export setting.
PIXEL_TOLERANCE = 1
SOLID = 192


@pytest.fixture(scope="module")
def exports() -> dict[PurePosixPath, bytes]:
    return build_exports(BRAND_DIR)


def _image(data: bytes) -> Image.Image:
    with Image.open(io.BytesIO(data)) as image:
        return image.convert("RGBA")


def _frames(data: bytes) -> dict[int, Image.Image]:
    with Image.open(io.BytesIO(data)) as image:
        assert isinstance(image, IcoImagePlugin.IcoImageFile)
        return {
            width: image.ico.getimage((width, height)).convert("RGBA")
            for width, height in sorted(image.info["sizes"])
        }


def _inked_colours(image: Image.Image) -> set[tuple[int, ...]]:
    data = image.tobytes()
    pixels = (tuple(data[index : index + 4]) for index in range(0, len(data), 4))
    return {pixel[:3] for pixel in pixels if pixel[3]}


def _same_pixels(first: Image.Image, second: Image.Image) -> bool:
    if first.size != second.size:
        return False
    return max(ImageChops.difference(first, second).tobytes()) <= PIXEL_TOLERANCE


def test_icon_pngs_cover_every_size(exports: dict[PurePosixPath, bytes]) -> None:
    for size in ICON_SIZES:
        assert _image(exports[PurePosixPath(f"png/sahh-icon-{size}.png")]).size == (size, size)


def test_mark_pngs_are_twice_the_readme_height(exports: dict[PurePosixPath, bytes]) -> None:
    for variant in ("light", "dark"):
        image = _image(exports[PurePosixPath(f"png/sahh-mark-{variant}@2x.png")])
        assert image.height == 2 * README_MARK_HEIGHT


def test_app_icon_holds_the_windows_sizes(exports: dict[PurePosixPath, bytes]) -> None:
    frames = _frames(exports[PurePosixPath("ico/sahh.ico")])

    assert tuple(frames) == APP_ICON_SIZES


@pytest.mark.parametrize("colour", ["black", "white"])
def test_tray_icons_use_the_compact_mark_below_24_px(
    exports: dict[PurePosixPath, bytes], colour: str
) -> None:
    frames = _frames(exports[PurePosixPath(f"ico/tray-{colour}.ico")])

    assert tuple(frames) == TRAY_COMPACT_SIZES + TRAY_FULL_SIZES
    for size in TRAY_COMPACT_SIZES:
        left, _, right, _ = frames[size].getchannel("A").getbbox() or (0, 0, 0, 0)
        assert right - left > size * 0.8, "the compact mark fills the width of its frame"
    for size in TRAY_FULL_SIZES:
        _, top, _, bottom = frames[size].getchannel("A").getbbox() or (0, 0, 0, 0)
        assert bottom - top < size * 0.7, "the full mark is wider than it is tall"


def test_tray_icons_differ_only_in_colour(exports: dict[PurePosixPath, bytes]) -> None:
    black = _frames(exports[PurePosixPath("ico/tray-black.ico")])
    white = _frames(exports[PurePosixPath("ico/tray-white.ico")])

    for size, frame in black.items():
        assert frame.getchannel("A").tobytes() == white[size].getchannel("A").tobytes()
        assert _inked_colours(frame) <= {(0, 0, 0)}
        assert _inked_colours(white[size]) <= {(255, 255, 255)}


@pytest.mark.parametrize("size", TRAY_COMPACT_SIZES)
def test_small_tray_frames_keep_solid_strokes(
    exports: dict[PurePosixPath, bytes], size: int
) -> None:
    alpha = _frames(exports[PurePosixPath("ico/tray-black.ico")])[size].getchannel("A")
    inked = [value for value in alpha.tobytes() if value]
    solid = [value for value in inked if value >= SOLID]

    assert len(solid) >= len(inked) * 0.4, "strokes stay solid rather than dissolving into grey"


def test_committed_exports_match_the_sources(exports: dict[PurePosixPath, bytes]) -> None:
    for relative, data in exports.items():
        committed = (BRAND_DIR / relative).read_bytes()
        if relative.suffix == ".ico":
            fresh, stored = _frames(data), _frames(committed)
            assert fresh.keys() == stored.keys(), relative
            assert all(_same_pixels(fresh[size], stored[size]) for size in fresh), relative
        else:
            assert _same_pixels(_image(data), _image(committed)), relative
