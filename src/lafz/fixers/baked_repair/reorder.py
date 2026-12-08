"""Conversion of visually ordered lines back to logical order."""

import unicodedata

from lafz.core.script import Script, TextDirection
from lafz.fixers.common.bidi import reorder_for_display

LEFT_TO_RIGHT_CLASS = "L"


def paragraph_direction(line: str, script: Script) -> TextDirection:
    """Return the direction a producer most likely laid ``line`` out in.

    Visual order hides the logical first character that UAX #9 rule P2 would use. A
    left-to-right paragraph that embeds a right-to-left run starts and ends with
    left-to-right letters in either order, while a right-to-left paragraph has a script
    letter at one end or both, so only lines with left-to-right letters at both ends are
    treated as left-to-right paragraphs.
    """
    if script.direction is TextDirection.LTR:
        return TextDirection.LTR
    strong = [
        char
        for char in line
        if script.is_script_letter(char) or unicodedata.bidirectional(char) == LEFT_TO_RIGHT_CLASS
    ]
    if (
        strong
        and not script.is_script_letter(strong[0])
        and not script.is_script_letter(strong[-1])
    ):
        return TextDirection.LTR
    return TextDirection.RTL


def reorder_visual_line(line: str, direction: TextDirection) -> str:
    """Return ``line`` in logical order, assuming it was stored in visual order.

    Running the Unicode Bidirectional Algorithm (UAX #9) over visual text reverses its
    right-to-left runs back while numbers and Latin runs keep their internal order. python-bidi
    does not mirror characters (rule L4), so the result matches producers that also reorder
    without mirroring; brackets inverted by other producers are left to bracket repair.
    """
    # TODO(shishtawyy): move combining marks that follow their letter in visual order in front
    # of it before reordering, so that vocalised text pre-shaped for display repairs too.
    return reorder_for_display(line, direction)
