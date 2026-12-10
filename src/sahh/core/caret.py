"""Caret stops in text, as text fields move the caret with the arrow keys."""

import unicodedata
from enum import StrEnum

CARRIAGE_RETURN = "\r"
LINE_FEED = "\n"
LINE_BREAKS = frozenset({CARRIAGE_RETURN, LINE_FEED})
ZERO_WIDTH_JOINER = "\u200d"
# Combining marks, variation selectors (Mn) and spacing marks (Mc) extend the character before
# them (UAX #29 rules GB9 and GB9a), so the caret never stops between them and their base.
EXTENDING_CATEGORIES = frozenset({"Mn", "Me", "Mc"})
# Emoji skin-tone modifiers attach to the emoji before them.
EMOJI_MODIFIERS = range(0x1F3FB, 0x1F400)
REGIONAL_INDICATORS = range(0x1F1E6, 0x1F200)
# ZWJ joins emoji into one cluster (GB11) but leaves letters, as in Persian, their own stops.
# Symbols above this point and other-symbol characters stand in for Extended_Pictographic.
PICTOGRAPHIC_START = 0x1F000
PICTOGRAPHIC_CATEGORY = "So"
# Conjoining jamo and precomposed syllables (Unicode chapter 3.12) for rules GB6 to GB8.
HANGUL_LEADING = (range(0x1100, 0x1160), range(0xA960, 0xA980))
HANGUL_VOWELS = (range(0x1160, 0x11A8), range(0xD7B0, 0xD7C7))
HANGUL_TRAILING = (range(0x11A8, 0x1200), range(0xD7CB, 0xD7FC))
HANGUL_SYLLABLES = range(0xAC00, 0xD7A4)
HANGUL_TRAILING_COUNT = 28


class CaretDirection(StrEnum):
    """Arrow key used to move the caret or extend a selection."""

    LEFT = "left"
    RIGHT = "right"


def caret_steps(text: str) -> int:
    """Return how many arrow-key presses move the caret across ``text``.

    The count approximates extended grapheme clusters (UAX #29): CRLF is one stop, a surrogate
    pair is one code point and so one stop, marks and emoji modifiers add none, emoji joined by
    ZWJ add none, regional indicators pair into one flag, and conjoining Hangul jamo form one
    syllable.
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


def code_point_caret_steps(text: str) -> int:
    """Return code-point caret stops in ``text``, treating CRLF as one stop.

    RichEdit (Windows 11 Notepad and WordPad) and Microsoft Word step across combining marks
    one code point at a time while still crossing CRLF and surrogate pairs in a single press.
    """
    return len(text.replace("\r\n", "\n"))


def _continues_cluster(char: str, previous: str, regional_run: int) -> bool:
    if not previous or previous in LINE_BREAKS:
        return previous == CARRIAGE_RETURN and char == LINE_FEED
    if char == ZERO_WIDTH_JOINER:
        return True
    if previous == ZERO_WIDTH_JOINER:
        return _is_pictographic(char)
    if ord(char) in REGIONAL_INDICATORS:
        return regional_run % 2 == 1
    if _joins_hangul(previous, char):
        return True
    return unicodedata.category(char) in EXTENDING_CATEGORIES or ord(char) in EMOJI_MODIFIERS


def _is_pictographic(char: str) -> bool:
    return ord(char) >= PICTOGRAPHIC_START or unicodedata.category(char) == PICTOGRAPHIC_CATEGORY


def _joins_hangul(previous: str, char: str) -> bool:
    before, after = _hangul_kind(previous), _hangul_kind(char)
    if before == "L":
        return after in {"L", "V", "LV", "LVT"}
    if before in {"LV", "V"}:
        return after in {"V", "T"}
    if before in {"LVT", "T"}:
        return after == "T"
    return False


def _hangul_kind(char: str) -> str | None:
    code = ord(char)
    if code in HANGUL_SYLLABLES:
        return "LV" if (code - HANGUL_SYLLABLES.start) % HANGUL_TRAILING_COUNT == 0 else "LVT"
    for kind, ranges in (("L", HANGUL_LEADING), ("V", HANGUL_VOWELS), ("T", HANGUL_TRAILING)):
        if any(code in block for block in ranges):
            return kind
    return None
