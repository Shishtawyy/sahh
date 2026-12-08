import hashlib
import io
import struct

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import IcoImagePlugin, Image

from tools.brand.ico import encode_ico

ICON_DIR_SIZE = 6
ENTRY_SIZE = 16
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
BITMAP_HEADER_SIZE = 40


def _noise(size: int, seed: int) -> Image.Image:
    data = hashlib.shake_256(str(seed).encode()).digest(size * size * 4)
    return Image.frombytes("RGBA", (size, size), data)


def _entries(ico: bytes) -> list[tuple[int, int, int, int]]:
    _, _, count = struct.unpack_from("<HHH", ico)
    entries = []
    for index in range(count):
        width, height, _, _, _, bits, length, offset = struct.unpack_from(
            "<BBBBHHII", ico, ICON_DIR_SIZE + index * ENTRY_SIZE
        )
        entries.append((width or 256, bits, length, offset))
        assert height == width
    return entries


def _frame(ico: bytes, size: int) -> Image.Image:
    with Image.open(io.BytesIO(ico)) as image:
        assert isinstance(image, IcoImagePlugin.IcoImageFile)
        return image.ico.getimage((size, size)).convert("RGBA")


@settings(max_examples=25, deadline=None)
@given(
    st.lists(st.sampled_from([16, 20, 24, 32, 48, 256]), min_size=1, unique=True),
    st.integers(min_value=0),
)
def test_every_frame_round_trips_through_pillow(sizes: list[int], seed: int) -> None:
    frames = [_noise(size, seed + size) for size in sizes]
    ico = encode_ico(frames)

    for frame in frames:
        assert _frame(ico, frame.width).tobytes() == frame.tobytes()


def test_frames_below_256_are_bitmaps_and_256_is_png() -> None:
    ico = encode_ico([_noise(16, 1), _noise(256, 2)])
    entries = {size: (bits, offset) for size, bits, _, offset in _entries(ico)}

    small_bits, small_offset = entries[16]
    header_size, width, height, _, bit_count = struct.unpack_from("<IiiHH", ico, small_offset)
    assert (small_bits, header_size, width, height, bit_count) == (
        32,
        BITMAP_HEADER_SIZE,
        16,
        32,
        32,
    )
    _, large_offset = entries[256]
    assert ico[large_offset : large_offset + len(PNG_SIGNATURE)] == PNG_SIGNATURE


def test_entries_are_ordered_by_size() -> None:
    ico = encode_ico([_noise(48, 1), _noise(16, 2), _noise(32, 3)])

    assert [size for size, *_ in _entries(ico)] == [16, 32, 48]


def test_mask_marks_fully_transparent_pixels() -> None:
    image = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    image.putpixel((0, 15), (255, 255, 255, 255))
    ico = encode_ico([image])
    _, _, _, offset = _entries(ico)[0]
    mask_offset = offset + BITMAP_HEADER_SIZE + 16 * 16 * 4

    first_row_bottom_up = ico[mask_offset : mask_offset + 4]
    assert first_row_bottom_up == bytes([0x7F, 0xFF, 0x00, 0x00])


@pytest.mark.parametrize(
    "frames",
    [
        [],
        [Image.new("RGBA", (16, 24))],
        [Image.new("RGBA", (512, 512))],
        [Image.new("RGBA", (16, 16)), Image.new("RGBA", (16, 16))],
    ],
    ids=["empty", "not-square", "too-large", "duplicate"],
)
def test_rejects_frames_an_icon_cannot_hold(frames: list[Image.Image]) -> None:
    with pytest.raises(ValueError, match="icon"):
        encode_ico(frames)
