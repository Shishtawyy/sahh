"""Reordering of text by the Unicode Bidirectional Algorithm."""

from bidi import get_display

from lafz.core.script import TextDirection

_BASE_DIRECTION = {TextDirection.RTL: "R", TextDirection.LTR: "L"}


def reorder_for_display(line: str, direction: TextDirection | None = None) -> str:
    """Return ``line`` with its right-to-left runs reversed as UAX #9 lays them out.

    The algorithm maps logical order to visual order and, applied to visual text, back to
    logical order. python-bidi does not mirror characters (rule L4) and keeps combining marks
    where the reversal leaves them (rule L3 is optional), so callers handle both.

    Args:
        line: One paragraph without its paragraph separator.
        direction: Paragraph direction; ``None`` takes it from the first strong character,
            as rules P2 and P3 do.

    Returns:
        The reordered line.
    """
    if direction is None:
        return str(get_display(line))
    return str(get_display(line, base_dir=_BASE_DIRECTION[direction]))
