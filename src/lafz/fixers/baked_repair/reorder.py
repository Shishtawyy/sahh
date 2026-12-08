"""Conversion of visually ordered lines back to logical order."""

from bidi import get_display

from lafz.core.script import TextDirection

_BASE_DIRECTION = {TextDirection.RTL: "R", TextDirection.LTR: "L"}


def reorder_visual_line(line: str, direction: TextDirection) -> str:
    """Return ``line`` in logical order, assuming it was stored in visual order.

    Running the Unicode Bidirectional Algorithm (UAX #9) over visual text reverses its
    right-to-left runs back while numbers and Latin runs keep their internal order. python-bidi
    does not mirror characters (rule L4), so the result matches producers that also reorder
    without mirroring; brackets inverted by other producers are left to bracket repair.
    """
    return str(get_display(line, base_dir=_BASE_DIRECTION[direction]))
