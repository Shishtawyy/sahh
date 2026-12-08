"""Reordering of text by the Unicode Bidirectional Algorithm."""

import unicodedata
from collections.abc import Sequence

from bidi import get_display

from lafz.core.script import MirroredPair, TextDirection

_BASE_DIRECTION = {TextDirection.RTL: "R", TextDirection.LTR: "L"}
# Invisible operators of bidi class BN. Rule X9 removes BN characters before levels are
# resolved, and python-bidi gives each the level of the character before it, so one placed
# after a bracket travels with that bracket and shows whether its run was reversed.
_LEVEL_PROBES = ("\u2061", "\u2062", "\u2063", "\u2064")
# Neutral (ON) characters that are neither brackets nor mirrored. Rule L1 resets whitespace,
# isolate controls and characters removed by X9 to the paragraph level before a segment
# separator or the end of the line, probes included, so one of these follows the probes there.
# Among neutrals it changes no resolved level; elsewhere it could split a run, so it is used
# only there.
_SENTINELS = ("\u2e3a", "\u2e3b", "\u2e3c", "\u2e3d")
_PROBES_PER_BRACKET = 2
# Implementations that keep characters removed by rule X9 treat them like BN in rule L1
# (UAX #9, section 5.2).
_RESET_BY_L1 = frozenset(
    {"WS", "BN", "LRI", "RLI", "FSI", "PDI", "LRE", "RLE", "LRO", "RLO", "PDF"}
)
_SEGMENT_ENDS = frozenset({"S", "B"})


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


def reorder_and_mirror(
    line: str, pairs: Sequence[MirroredPair], direction: TextDirection | None = None
) -> str:
    """Return ``line`` in visual order with brackets at odd levels mirrored (rule L4).

    python-bidi does not report resolved levels, so each bracket is followed by two probe
    characters that keep the bracket's level. In visual order the first probe sits right of a
    bracket whose run kept its order and left of one whose run was reversed. The second probe
    shields the first from neighbouring brackets.

    Args:
        line: One paragraph of logical text without its paragraph separator.
        pairs: Bracket pairs whose glyphs mirror.
        direction: Paragraph direction, as for ``reorder_for_display``.

    Returns:
        The line in visual order. A line that already holds nearly every probe or sentinel
        character is reordered without mirroring.
    """
    mirror = {pair.opening: pair.closing for pair in pairs}
    mirror.update({pair.closing: pair.opening for pair in pairs})
    probes = [char for char in _LEVEL_PROBES if char not in line]
    sentinels = [char for char in _SENTINELS if char not in line]
    if len(probes) < _PROBES_PER_BRACKET or not sentinels:
        return reorder_for_display(line, direction)
    marker, shield, sentinel = probes[0], probes[1], sentinels[0]
    trailing = _trailing_positions(line)
    probed = "".join(
        _probe(char, marker + shield + (sentinel if index in trailing else ""), mirror)
        for index, char in enumerate(line)
    )
    visual = reorder_for_display(probed, direction)
    mirrored = (
        mirror[char] if char in mirror and index > 0 and visual[index - 1] == marker else char
        for index, char in enumerate(visual)
    )
    return "".join(char for char in mirrored if char not in (marker, shield, sentinel))


def _probe(char: str, probe: str, mirror: dict[str, str]) -> str:
    return char + probe if char in mirror else char


def _trailing_positions(line: str) -> frozenset[int]:
    """Return the positions followed only by characters that rule L1 resets."""
    positions: set[int] = set()
    resettable = True
    for index in reversed(range(len(line))):
        if resettable:
            positions.add(index)
        bidi_class = unicodedata.bidirectional(line[index])
        resettable = bidi_class in _SEGMENT_ENDS or (resettable and bidi_class in _RESET_BY_L1)
    return frozenset(positions)
