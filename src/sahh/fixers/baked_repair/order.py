"""Evidence on whether a line is stored in visual rather than logical order."""

import itertools
import unicodedata
from collections.abc import Iterator
from typing import Protocol

from sahh.core.script import Script

NONSPACING_MARK = "Mn"
FORM_NAME_SUFFIX = " FORM"
ISOLATED = "ISOLATED"
FINAL = "FINAL"
INITIAL = "INITIAL"
MEDIAL = "MEDIAL"
JOINING_FORMS = (ISOLATED, FINAL, INITIAL, MEDIAL)
JOINS_FOLLOWING = frozenset({INITIAL, MEDIAL})
JOINS_PRECEDING = frozenset({MEDIAL, FINAL})


class OrderDetector(Protocol):
    """Scores how strongly a line appears to be stored in visual order."""

    def score(self, line: str) -> float | None:
        """Return a score in ``[-1, 1]``, positive for visual order, or None without evidence."""
        ...


class JoiningFormOrder:
    """Reads the order of a line from the joining forms of its presentation forms.

    In logical order a letter that joins the following letter is followed by one that joins
    the preceding letter, and vice versa; reversing the line reverses that relation. Each
    pair of adjacent forms that fits only one order votes for it, and the score is the
    balance of the votes. Word edges count as non-joining neighbours.
    """

    def __init__(self, script: Script) -> None:
        self._script = script

    def score(self, line: str) -> float | None:
        """Return the balance of visual over logical votes, or None if no pair votes."""
        visual = logical = 0
        for run in self._runs(line):
            padded = [ISOLATED, *run, ISOLATED]
            for previous, following in itertools.pairwise(padded):
                fits_logical = _fits(previous, following)
                fits_visual = _fits(following, previous)
                visual += fits_visual and not fits_logical
                logical += fits_logical and not fits_visual
        votes = visual + logical
        return (visual - logical) / votes if votes else None

    def _runs(self, line: str) -> Iterator[list[str]]:
        run: list[str] = []
        for char in line:
            if unicodedata.category(char) == NONSPACING_MARK:
                continue
            form = self._joining_form(char)
            if form is not None:
                run.append(form)
            elif run:
                yield run
                run = []
        if run:
            yield run

    def _joining_form(self, char: str) -> str | None:
        if not self._script.is_presentation_form(char):
            return None
        name = unicodedata.name(char, "")
        return next(
            (form for form in JOINING_FORMS if name.endswith(form + FORM_NAME_SUFFIX)), None
        )


def _fits(first: str, second: str) -> bool:
    """Return whether ``second`` may follow ``first`` in logical order."""
    return (first in JOINS_FOLLOWING) == (second in JOINS_PRECEDING)
