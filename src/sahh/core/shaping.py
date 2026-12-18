"""Contextual shaping data of a script, populated from language-pack data."""

import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from sahh.errors import InvalidShapingDataError

# ArabicShaping.txt: characters it does not list are transparent when their general category
# is Mn, Me or Cf, and non-joining otherwise.
TRANSPARENT_CATEGORIES = frozenset({"Mn", "Me", "Cf"})
LIGATURE_LENGTH = 2


class ShapingMode(StrEnum):
    """How shaped text is laid out for the receiving application."""

    SHAPE_AND_REVERSE = "shape_and_reverse"
    """Visual order, for engines that implement neither shaping nor bidi."""

    SHAPE_ONLY = "shape_only"
    """Logical order, for engines that implement bidi but not shaping."""


class JoiningType(StrEnum):
    """Unicode joining type (Joining_Type property, UAX #44) of a character."""

    RIGHT = "R"
    """Joins the preceding character only."""

    DUAL = "D"
    """Joins the preceding and the following character."""

    JOIN_CAUSING = "C"
    """Joins both neighbours without changing its own shape, such as tatweel and ZWJ."""

    TRANSPARENT = "T"
    """Is skipped when finding the neighbours that decide joining, such as harakat."""

    NON_JOINING = "U"
    """Joins neither neighbour, such as ZWNJ, spaces and letters of other scripts."""


def _require_single_character(text: str) -> None:
    if len(text) != 1:
        message = f"a form must be a single character, got {text!r}"
        raise InvalidShapingDataError(message)


@dataclass(frozen=True, slots=True)
class ContextualForms:
    """Presentation forms of one letter or ligature; None where Unicode encodes no form."""

    isolated: str | None
    final: str | None
    initial: str | None
    medial: str | None

    def __post_init__(self) -> None:
        forms = [
            form
            for form in (self.isolated, self.final, self.initial, self.medial)
            if form is not None
        ]
        if not forms:
            message = "contextual forms need at least one form"
            raise InvalidShapingDataError(message)
        for form in forms:
            _require_single_character(form)

    def select(self, *, joins_preceding: bool, joins_following: bool) -> str | None:
        """Return the form for the sides the character joins, or None if it is not encoded."""
        if joins_preceding:
            return self.medial if joins_following else self.final
        return self.initial if joins_following else self.isolated


@dataclass(frozen=True, slots=True)
class ShapingTable:
    """Joining behaviour and presentation forms of a script's characters.

    Attributes:
        unicode_version: Version of the Unicode Character Database the data comes from.
        joining_types: Joining type of each listed character.
        forms: Presentation forms keyed by the letter they stand for.
        ligatures: Presentation forms keyed by the two letters they replace.
    """

    unicode_version: str
    joining_types: Mapping[str, JoiningType]
    forms: Mapping[str, ContextualForms]
    ligatures: Mapping[str, ContextualForms]

    def __post_init__(self) -> None:
        for letter in (*self.joining_types, *self.forms):
            _require_single_character(letter)
        for sequence in self.ligatures:
            if len(sequence) != LIGATURE_LENGTH:
                message = f"a ligature must replace two characters, got {sequence!r}"
                raise InvalidShapingDataError(message)
        # Frozen dataclasses do not freeze mutable containers handed to them.
        object.__setattr__(self, "joining_types", MappingProxyType(dict(self.joining_types)))
        object.__setattr__(self, "forms", MappingProxyType(dict(self.forms)))
        object.__setattr__(self, "ligatures", MappingProxyType(dict(self.ligatures)))

    def joining_type(self, char: str) -> JoiningType:
        """Return the joining type of ``char``, applying the Unicode default if unlisted."""
        listed = self.joining_types.get(char)
        if listed is not None:
            return listed
        if unicodedata.category(char) in TRANSPARENT_CATEGORIES:
            return JoiningType.TRANSPARENT
        return JoiningType.NON_JOINING

    def forms_of(self, letter: str) -> ContextualForms | None:
        """Return the presentation forms of ``letter``, or None if it has none."""
        return self.forms.get(letter)

    def ligature_of(self, sequence: str) -> ContextualForms | None:
        """Return the ligature forms replacing the two letters of ``sequence``, if any."""
        return self.ligatures.get(sequence)
