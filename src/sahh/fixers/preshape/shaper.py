"""Contextual shaping of logical text into presentation forms, driven by pack data.

The joining rules follow the Unicode Standard, chapter 9 (Arabic, "Cursive Joining"): a
character joins a neighbour when both sides allow it, transparent characters are skipped when
finding neighbours, join-causing characters such as tatweel and ZWJ join both sides, and lam
followed by alef forms the mandatory ligature.
"""

import unicodedata
from collections.abc import Sequence

from sahh.core.shaping import ContextualForms, JoiningType, ShapingTable

JOINS_PRECEDING = frozenset({JoiningType.RIGHT, JoiningType.DUAL, JoiningType.JOIN_CAUSING})
JOINS_FOLLOWING = frozenset({JoiningType.DUAL, JoiningType.JOIN_CAUSING})
FORMED = frozenset({JoiningType.RIGHT, JoiningType.DUAL})
# Bidi classes from UnicodeData.txt field 4 (UAX #9, table 4).
NONSPACING_MARK = "NSM"
RIGHT_TO_LEFT_CLASSES = frozenset({"R", "AL"})


class Shaper:
    """Replaces letters with the presentation forms their neighbours call for.

    The output keeps logical order, every mark and every character that has no presentation
    form, so folding it with NFKC gives back the input when the input is in NFKC.
    """

    def __init__(self, table: ShapingTable) -> None:
        """Create a shaper.

        Args:
            table: Joining types and presentation forms of the script.
        """
        self._table = table

    @property
    def table(self) -> ShapingTable:
        """Shaping data the shaper uses."""
        return self._table

    def shape(self, text: str) -> str:
        """Return ``text`` with each letter in its contextual presentation form."""
        types = [self._effective_type(char) for char in text]
        shaped: list[str] = []
        index = 0
        while index < len(text):
            joins_preceding = types[index] in JOINS_PRECEDING and _neighbour_joins(
                types, range(index - 1, -1, -1), JOINS_FOLLOWING
            )
            ligature = self._ligature(text, index, joins_preceding=joins_preceding)
            if ligature is not None:
                shaped.append(ligature)
                index += 2
                continue
            joins_following = types[index] in JOINS_FOLLOWING and _neighbour_joins(
                types, range(index + 1, len(text)), JOINS_PRECEDING
            )
            shaped.append(
                self._form(
                    text[index], joins_preceding=joins_preceding, joins_following=joins_following
                )
            )
            index += 1
        return "".join(shaped)

    def _effective_type(self, char: str) -> JoiningType:
        # A letter joins only on the sides that Unicode encodes forms for: an application
        # without a shaper shows its base character in isolated shape, which no neighbour may
        # join.
        joining_type = self._table.joining_type(char)
        if joining_type not in FORMED:
            return joining_type
        forms = self._table.forms_of(char)
        if forms is None or forms.final is None:
            return JoiningType.NON_JOINING
        if joining_type is JoiningType.DUAL and forms.initial and forms.medial:
            return JoiningType.DUAL
        return JoiningType.RIGHT

    def _ligature(self, text: str, index: int, *, joins_preceding: bool) -> str | None:
        # Only adjacent letters ligate: a mark between them would follow the ligature, and
        # folding would put it after the alef.
        forms = self._table.ligature_of(text[index : index + 2])
        if forms is None:
            return None
        return forms.select(joins_preceding=joins_preceding, joins_following=False)

    def _form(self, char: str, *, joins_preceding: bool, joins_following: bool) -> str:
        forms: ContextualForms | None = self._table.forms_of(char)
        if forms is None:
            return char
        selected = forms.select(joins_preceding=joins_preceding, joins_following=joins_following)
        return selected or char


def _neighbour_joins(
    types: Sequence[JoiningType], indices: range, joining: frozenset[JoiningType]
) -> bool:
    for index in indices:
        if types[index] is not JoiningType.TRANSPARENT:
            return types[index] in joining
    return False


def move_marks_before_bases(text: str) -> str:
    """Return ``text`` with the marks of each right-to-left letter moved before it, reversed.

    Reversing a right-to-left run puts a letter's marks before it in reverse order; engines
    that attach a combining mark to the preceding glyph need them after it in logical order,
    so the marks are placed where the reversal turns them around (UAX #9, L3). Only nonspacing
    marks (bidi class NSM) on letters of class R or AL move: marks on left-to-right letters are
    not reversed, and format controls such as isolates and joiners must keep their places.
    """
    moved: list[str] = []
    base_index: int | None = None
    for char in text:
        if base_index is not None and unicodedata.bidirectional(char) == NONSPACING_MARK:
            moved.insert(base_index, char)
            continue
        is_right_to_left = unicodedata.bidirectional(char) in RIGHT_TO_LEFT_CLASSES
        base_index = len(moved) if is_right_to_left else None
        moved.append(char)
    return "".join(moved)
