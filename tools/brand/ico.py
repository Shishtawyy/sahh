"""Write Windows icon files from RGBA frames.

Frames below 256 px are stored as 32-bit bitmaps with an AND mask and the 256 px frame as PNG,
the layout Windows has documented since Vista. Bitmap frames load in every icon reader,
including those that predate PNG frames, and the PNG frame keeps the largest image small.
"""

import io
import struct
from collections.abc import Sequence

from PIL import Image

MAX_SIZE = 256
_ICON_TYPE = 1
_DIRECTORY = struct.Struct("<HHH")
_ENTRY = struct.Struct("<BBBBHHII")
_BITMAP_HEADER = struct.Struct("<IiiHHIIiiII")
_BITS_PER_PIXEL = 32
_PLANES = 1
_MASK_ROW_ALIGNMENT = 32


def _validate(frames: Sequence[Image.Image]) -> None:
    if not frames:
        message = "an icon needs at least one frame"
        raise ValueError(message)
    sizes = [frame.size for frame in frames]
    for width, height in sizes:
        if width != height or not 1 <= width <= MAX_SIZE:
            message = f"an icon frame must be square and {MAX_SIZE} px or less: {width}x{height}"
            raise ValueError(message)
    if len(set(sizes)) != len(sizes):
        message = "an icon cannot hold two frames of the same size"
        raise ValueError(message)


def _and_mask(alpha: Image.Image) -> bytes:
    width, height = alpha.size
    row_bytes = -(-width // _MASK_ROW_ALIGNMENT) * (_MASK_ROW_ALIGNMENT // 8)
    pixels = alpha.tobytes()
    rows = []
    for y in reversed(range(height)):
        row = bytearray(row_bytes)
        for x in range(width):
            if pixels[y * width + x] == 0:
                row[x // 8] |= 0x80 >> (x % 8)
        rows.append(bytes(row))
    return b"".join(rows)


def _bitmap(frame: Image.Image) -> bytes:
    size = frame.width
    colour = frame.transpose(Image.Transpose.FLIP_TOP_BOTTOM).tobytes("raw", "BGRA")
    mask = _and_mask(frame.getchannel("A"))
    header = _BITMAP_HEADER.pack(
        _BITMAP_HEADER.size,
        size,
        size * 2,
        _PLANES,
        _BITS_PER_PIXEL,
        0,
        len(colour) + len(mask),
        0,
        0,
        0,
        0,
    )
    return header + colour + mask


def _png(frame: Image.Image) -> bytes:
    buffer = io.BytesIO()
    frame.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def encode_ico(frames: Sequence[Image.Image]) -> bytes:
    """Return an ICO file holding ``frames``, smallest first.

    Raises:
        ValueError: There are no frames, a frame is not square or exceeds 256 px, or two
            frames share a size.
    """
    _validate(frames)
    ordered = sorted((frame.convert("RGBA") for frame in frames), key=lambda f: f.width)
    payloads = [_png(f) if f.width == MAX_SIZE else _bitmap(f) for f in ordered]
    offset = _DIRECTORY.size + _ENTRY.size * len(ordered)
    entries = []
    for frame, payload in zip(ordered, payloads, strict=True):
        stored_size = frame.width % MAX_SIZE
        entries.append(
            _ENTRY.pack(
                stored_size, stored_size, 0, 0, _PLANES, _BITS_PER_PIXEL, len(payload), offset
            )
        )
        offset += len(payload)
    directory = _DIRECTORY.pack(0, _ICON_TYPE, len(ordered))
    return directory + b"".join(entries) + b"".join(payloads)
