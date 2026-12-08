"""Read and replace the viewBox of the brand SVG sources.

Exports fit a source into a canvas of another shape by widening its viewBox around the
centre. The drawing itself is never edited, so the exported geometry is the source geometry.
"""

import re
from dataclasses import dataclass

_VIEWBOX = re.compile(r'viewBox="([^"]*)"')
_VIEWBOX_DECIMALS = 3
_VIEWBOX_VALUES = 4


def format_number(value: float, decimals: int) -> str:
    """Return ``value`` rounded to ``decimals`` places without trailing zeros."""
    text = f"{value:.{decimals}f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text


@dataclass(frozen=True)
class ViewBox:
    """An SVG viewBox in user units."""

    x: float
    y: float
    width: float
    height: float

    @property
    def centre(self) -> tuple[float, float]:
        """Return the centre point of the box."""
        return (self.x + self.width / 2, self.y + self.height / 2)

    def __str__(self) -> str:
        values = (self.x, self.y, self.width, self.height)
        return " ".join(format_number(value, _VIEWBOX_DECIMALS) for value in values)


def read_viewbox(svg: str) -> ViewBox:
    """Return the viewBox of the root element.

    Raises:
        ValueError: The document has no viewBox or it does not hold four numbers.
    """
    match = _VIEWBOX.search(svg)
    if match is None:
        message = "the SVG has no viewBox attribute"
        raise ValueError(message)
    values = [float(part) for part in match.group(1).replace(",", " ").split()]
    if len(values) != _VIEWBOX_VALUES:
        message = f"the viewBox {match.group(1)!r} does not hold four numbers"
        raise ValueError(message)
    return ViewBox(*values)


def with_viewbox(svg: str, box: ViewBox) -> str:
    """Return the document with the root viewBox replaced by ``box``."""
    return _VIEWBOX.sub(f'viewBox="{box}"', svg, count=1)


def fit(box: ViewBox, aspect: float) -> ViewBox:
    """Return the smallest box of the given width-to-height ratio centred on ``box``."""
    ratio = box.width / box.height
    if ratio == aspect:
        return box
    centre_x, centre_y = box.centre
    if ratio < aspect:
        width, height = box.height * aspect, box.height
    else:
        width, height = box.width, box.width / aspect
    return ViewBox(centre_x - width / 2, centre_y - height / 2, width, height)
