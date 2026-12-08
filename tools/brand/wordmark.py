"""Build the wordmark: the mark beside the Latin word set in outlines.

Usage:
    uv run python -m tools.brand.wordmark --font /path/to/Outfit[wght].ttf

The word is shaped with HarfBuzz so kerning matches the typeface, then written as path data, so
no font is needed to display the wordmark. Its x-height equals the height of the bowl of the
ص, and the weight is chosen so that the stems match the 140-unit strokes of the Kufi letters;
``docs/brand.md`` records the typeface and its licence.
"""

import argparse
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import uharfbuzz

from tools.brand.raster import ink_bounds
from tools.brand.svg import ViewBox, format_number, read_viewbox, with_viewbox

WORD = "Sahh"
# The bowl of the ص spans y = -340 to 0 in the mark's units.
BOWL_HEIGHT = 340
# Outfit Black has 196-unit stems; at the scale that matches the bowl height they measure 140
# units, the stroke width of the Kufi letters.
WEIGHT = 900
# Two stroke widths separate the mark from the word.
GAP = 280
VARIANTS = {"light": "#1E2A5A", "dark": "#FFFFFF"}
DEFAULT_BRAND_DIR = Path(__file__).resolve().parents[2] / "assets" / "brand"
_PATH_DECIMALS = 2
_QUADRATIC_POINTS = 2
_BODY = re.compile(r"</title>(.*)</svg>\s*$", re.DOTALL)

_LOGGER = logging.getLogger(__name__)

Point = tuple[float, float]


class PathPen:
    """Collect glyph outlines as SVG path data, flipping the y axis of font space.

    Implements the drawing calls of the fontTools pen protocol that HarfBuzz issues.
    """

    def __init__(self, scale: float = 1, offset: Point = (0, 0)) -> None:
        self._scale = scale
        self._offset = offset
        self._commands: list[str] = []

    @property
    def path(self) -> str:
        """Return the path data collected so far."""
        return "".join(self._commands)

    def _point(self, point: Point) -> str:
        x = self._offset[0] + point[0] * self._scale
        y = self._offset[1] - point[1] * self._scale
        return f"{format_number(x, _PATH_DECIMALS)},{format_number(y, _PATH_DECIMALS)}"

    def moveTo(self, point: Point) -> None:
        """Start a contour at ``point``."""
        self._commands.append(f"M{self._point(point)}")

    def lineTo(self, point: Point) -> None:
        """Draw a line to ``point``."""
        self._commands.append(f"L{self._point(point)}")

    def qCurveTo(self, *points: Point) -> None:
        """Draw a quadratic curve through one control point.

        Raises:
            ValueError: More than one control point is given; HarfBuzz resolves implied
                on-curve points before drawing, so a run indicates another caller.
        """
        if len(points) != _QUADRATIC_POINTS:
            message = "a quadratic segment needs exactly one control point"
            raise ValueError(message)
        control, end = points
        self._commands.append(f"Q{self._point(control)} {self._point(end)}")

    def curveTo(self, first: Point, second: Point, end: Point) -> None:
        """Draw a cubic curve."""
        self._commands.append(f"C{self._point(first)} {self._point(second)} {self._point(end)}")

    def closePath(self) -> None:
        """Close the current contour."""
        self._commands.append("Z")

    def endPath(self) -> None:
        """End an open contour; glyph outlines have none to close."""


PenCommand = Literal["moveTo", "lineTo", "qCurveTo", "curveTo", "closePath"]
Segment = tuple[PenCommand, tuple[Point, ...]]


class RecordingPen:
    """Record glyph outlines as pen calls in font units, shifted by the current origin."""

    def __init__(self) -> None:
        self.origin = 0.0
        self.segments: list[Segment] = []

    def _record(self, command: PenCommand, points: tuple[Point, ...]) -> None:
        shifted = tuple((self.origin + x, y) for x, y in points)
        self.segments.append((command, shifted))

    def moveTo(self, point: Point) -> None:
        """Record the start of a contour."""
        self._record("moveTo", (point,))

    def lineTo(self, point: Point) -> None:
        """Record a line."""
        self._record("lineTo", (point,))

    def qCurveTo(self, *points: Point) -> None:
        """Record a quadratic curve."""
        self._record("qCurveTo", points)

    def curveTo(self, *points: Point) -> None:
        """Record a cubic curve."""
        self._record("curveTo", points)

    def closePath(self) -> None:
        """Record the end of a contour."""
        self._record("closePath", ())

    def endPath(self) -> None:
        """Ignore open contours; glyph outlines have none."""


@dataclass(frozen=True)
class ShapedWord:
    """A shaped word in font units, y pointing up as in the font.

    Attributes:
        segments: Pen calls that draw every glyph at its shaped position.
        x_height: Height of the lowercase x.
        ink: Left and right edges of the painted outlines.
    """

    segments: tuple[Segment, ...]
    x_height: float
    ink: tuple[float, float]


def _glyphs(font: uharfbuzz.Font, text: str) -> list[tuple[int, int]]:
    buffer = uharfbuzz.Buffer()
    buffer.add_str(text)
    buffer.guess_segment_properties()
    uharfbuzz.shape(font, buffer, {"kern": True})
    return [
        (int(info.codepoint), int(position.x_advance))
        for info, position in zip(buffer.glyph_infos, buffer.glyph_positions, strict=True)
    ]


def shape_word(font_path: Path, text: str, weight: float) -> ShapedWord:
    """Shape ``text`` with the variable font at ``font_path`` and return its outlines."""
    font = uharfbuzz.Font(uharfbuzz.Face(uharfbuzz.Blob.from_file_path(str(font_path))))
    font.set_variations({"wght": weight})
    (x_glyph, _), *_ = _glyphs(font, "x")
    x_height = float(font.get_glyph_extents(x_glyph).y_bearing)
    pen = RecordingPen()
    edges: list[float] = []
    for glyph, advance in _glyphs(font, text):
        font.draw_glyph_with_pen(glyph, pen)
        extents = font.get_glyph_extents(glyph)
        left = pen.origin + extents.x_bearing
        edges += [left, left + extents.width]
        pen.origin += advance
    return ShapedWord(tuple(pen.segments), x_height, (min(edges), max(edges)))


def _draw(segment: Segment, pen: PathPen) -> None:
    command, points = segment
    if command == "moveTo":
        pen.moveTo(*points)
    elif command == "lineTo":
        pen.lineTo(*points)
    elif command == "qCurveTo":
        pen.qCurveTo(*points)
    elif command == "curveTo":
        pen.curveTo(*points)
    else:
        pen.closePath()


def mark_body(mark_svg: str) -> str:
    """Return the drawing of a mark SVG without its root element and title.

    Raises:
        ValueError: The document does not end with a title followed by the drawing.
    """
    match = _BODY.search(mark_svg)
    if match is None:
        message = "the mark SVG has no title followed by its drawing"
        raise ValueError(message)
    return match.group(1)


def compose(mark_svg: str, mark_ink: ViewBox, word: ShapedWord, fill: str, gap: float) -> str:
    """Return the wordmark SVG: the mark unchanged, then the word to its right.

    The word sits on the mark's baseline at y = 0, starts ``gap`` units after the mark's ink,
    and the right margin repeats the mark's left margin. The box keeps the mark's height unless
    the word reaches beyond it.
    """
    mark_box = read_viewbox(mark_svg)
    scale = BOWL_HEIGHT / word.x_height
    word_left = mark_ink.x + mark_ink.width + gap
    pen = PathPen(scale=scale, offset=(word_left - word.ink[0] * scale, 0))
    for segment in word.segments:
        _draw(segment, pen)
    margin = mark_ink.x - mark_box.x
    right = word_left + (word.ink[1] - word.ink[0]) * scale + margin
    # Control points bound a glyph from outside, so the box never clips a word taller or
    # deeper than the mark.
    heights = [y for _, points in word.segments for _, y in points]
    top = min(mark_box.y, -max(heights, default=0) * scale - margin)
    bottom = max(mark_box.y + mark_box.height, -min(heights, default=0) * scale + margin)
    box = ViewBox(mark_box.x, top, right - mark_box.x, bottom - top)
    root = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}" role="img" '
        f'aria-label="{WORD}"><title>{WORD}</title>'
    )
    return with_viewbox(
        f'{root}{mark_body(mark_svg)}<path fill="{fill}" d="{pen.path}"/></svg>', box
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--font", type=Path, required=True, help="Outfit variable font")
    parser.add_argument("--brand-dir", type=Path, default=DEFAULT_BRAND_DIR)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    word = shape_word(arguments.font, WORD, WEIGHT)
    for variant, fill in VARIANTS.items():
        mark = (arguments.brand_dir / f"sahh-mark-{variant}.svg").read_text(encoding="utf-8")
        path = arguments.brand_dir / f"sahh-wordmark-{variant}.svg"
        wordmark = compose(mark, ink_bounds(mark), word, fill, GAP)
        path.write_text(f"{wordmark}\n", encoding="utf-8")
        _LOGGER.info("wrote %s", path)


if __name__ == "__main__":
    main()
