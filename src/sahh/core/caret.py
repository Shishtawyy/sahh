"""Caret stops in text, as text fields move the caret with the arrow keys."""

import unicodedata
from enum import StrEnum

CARRIAGE_RETURN = "\r"
LINE_FEED = "\n"
ZERO_WIDTH_JOINER = "\u200d"
# Combining marks, variation selectors (Mn) and spacing marks (Mc) extend the character before
# them (UAX #29 rules GB9 and GB9a), so the caret never stops between them and their base.
EXTENDING_CATEGORIES = frozenset({"Mn", "Me", "Mc"})
# Emoji skin-tone modifiers attach to the emoji before them.
EMOJI_MODIFIERS = range(0x1F3FB, 0x1F400)
REGIONAL_INDICATORS = range(0x1F1E6, 0x1F200)


class CaretDirection(StrEnum):
    """Arrow key used to move the caret or extend a selection."""

    LEFT = "left"
    RIGHT = "right"


def caret_steps(text: str) -> int:
    """Return how many arrow-key presses move the caret across ``text``.

    The count approximates extended grapheme clusters (UAX #29): CRLF is one stop, a surrogate
    pair is one code point and so one stop, and marks, emoji modifiers and characters joined by
    ZWJ add none; regional indicators pair into one flag. Hangul syllable sequences of
    conjoining jamo are counted per code point.
    """
    steps = 0
    previous = ""
    regional_run = 0
    for char in text:
        if not _continues_cluster(char, previous, regional_run):
            steps += 1
        regional_run = regional_run + 1 if ord(char) in REGIONAL_INDICATORS else 0
        previous = char
    return steps


def _continues_cluster(char: str, previous: str, regional_run: int) -> bool:
    if not previous:
        return False
    if previous == CARRIAGE_RETURN:
        return char == LINE_FEED
    if previous == LINE_FEED:
        return False
    if ZERO_WIDTH_JOINER in (previous, char):
        return True
    if ord(char) in REGIONAL_INDICATORS:
        return regional_run % 2 == 1
    return unicodedata.category(char) in EXTENDING_CATEGORIES or ord(char) in EMOJI_MODIFIERS
