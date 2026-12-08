"""Render brand SVG sources to RGBA images with resvg.

resvg is deterministic and ships as a wheel, so the same source renders to the same pixels on
every machine that regenerates the exports.
"""

import io

import resvg_py
from PIL import Image

from tools.brand.svg import fit, read_viewbox, with_viewbox


def render(svg: str, width: int, height: int) -> Image.Image:
    """Render ``svg`` centred in a transparent canvas of ``width`` by ``height`` pixels."""
    fitted = with_viewbox(svg, fit(read_viewbox(svg), width / height))
    png = resvg_py.svg_to_bytes(
        svg_string=fitted, width=width, height=height, skip_system_fonts=True
    )
    with Image.open(io.BytesIO(png)) as image:
        return image.convert("RGBA")
