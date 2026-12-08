"""Render brand SVG sources to RGBA images with resvg.

resvg is deterministic and ships as a wheel, so the same source renders to the same pixels on
every machine that regenerates the exports.
"""

import io

import resvg_py
from PIL import Image

from tools.brand.svg import ViewBox, fit, read_viewbox, with_viewbox

# Two pixels per unit keep the measuring error of ink_bounds below one user unit.
_INK_PIXELS_PER_UNIT = 2


def render(svg: str, width: int, height: int) -> Image.Image:
    """Render ``svg`` centred in a transparent canvas of ``width`` by ``height`` pixels."""
    fitted = with_viewbox(svg, fit(read_viewbox(svg), width / height))
    png = resvg_py.svg_to_bytes(
        svg_string=fitted, width=width, height=height, skip_system_fonts=True
    )
    with Image.open(io.BytesIO(png)) as image:
        return image.convert("RGBA")


def encode_png(image: Image.Image) -> bytes:
    """Return ``image`` as optimised PNG bytes."""
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def ink_bounds(svg: str) -> ViewBox:
    """Return the bounding box of the painted pixels of ``svg`` in its user units.

    The bounds are measured on a render rather than computed from the path data, so curves,
    gradients and strokes count as drawn. The error is below one user unit.

    Raises:
        ValueError: Nothing in the document is painted.
    """
    box = read_viewbox(svg)
    width = round(box.width * _INK_PIXELS_PER_UNIT)
    height = round(box.height * _INK_PIXELS_PER_UNIT)
    bounds = render(svg, width, height).getchannel("A").getbbox()
    if bounds is None:
        message = "the SVG paints nothing"
        raise ValueError(message)
    left, top, right, bottom = (value / _INK_PIXELS_PER_UNIT for value in bounds)
    return ViewBox(box.x + left, box.y + top, right - left, bottom - top)
