"""Writing-system model populated from language-pack data."""

import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from sahh.core.shaping import ShapingTable
from sahh.errors import InvalidCodepointRangeError, InvalidMirroredPairError

MAX_CODEPOINT = 0x10FFFF
LETTER_CATEGORY_PREFIX = "L"


class TextDirection(StrEnum):
    """Dominant direction of a script."""

    LTR = "ltr"
    RTL = "rtl"


@dataclass(frozen=True, slots=True)
class CodepointRange:
    """Inclusive range of Unicode code points."""

    first: int
    last: int

    def __post_init__(self) -> None:
        if not 0 <= self.first <= self.last <= MAX_CODEPOINT:
            message = f"invalid code point range {self.first:04X}-{self.last:04X}"
            raise InvalidCodepointRangeError(message)

    def contains(self, char: str) -> bool:
        """Return whether ``char`` lies inside the range."""
        return self.first <= ord(char) <= self.last


@dataclass(frozen=True, slots=True)
class MirroredPair:
    """Opening and closing characters whose glyphs mirror in right-to-left runs."""

    opening: str
    closing: str

    def __post_init__(self) -> None:
        if len(self.opening) != 1 or len(self.closing) != 1:
            message = f"mirrored pair must be two single characters: {self!r}"
            raise InvalidMirroredPairError(message)


@dataclass(frozen=True, slots=True)
class Script:
    """Unicode properties of a writing system that fixers rely on.

    Attributes:
        script_id: ISO 15924 code, for example ``Latn``.
        direction: Dominant text direction.
        letter_ranges: Blocks holding the script's logical letters.
        presentation_form_ranges: Blocks holding glyph-level compatibility forms.
        word_ligature_ranges: Presentation forms that stand for whole words and are also typed
            on purpose, so they are no evidence that text was baked.
        mirrored_pairs: Bracket pairs mirrored in right-to-left runs.
        shaping: Joining types and presentation forms, or None if the script is not shaped.
    """

    script_id: str
    direction: TextDirection
    letter_ranges: tuple[CodepointRange, ...]
    presentation_form_ranges: tuple[CodepointRange, ...]
    word_ligature_ranges: tuple[CodepointRange, ...]
    mirrored_pairs: tuple[MirroredPair, ...]
    shaping: ShapingTable | None = None

    def is_presentation_form(self, char: str) -> bool:
        """Return whether ``char`` is one of the script's presentation forms."""
        return any(block.contains(char) for block in self.presentation_form_ranges)

    def is_word_ligature(self, char: str) -> bool:
        """Return whether ``char`` is a word ligature of the script."""
        return any(block.contains(char) for block in self.word_ligature_ranges)

    def is_script_letter(self, char: str) -> bool:
        """Return whether ``char`` is a letter of the script, in any form."""
        in_script = self.is_presentation_form(char) or any(
            block.contains(char) for block in self.letter_ranges
        )
        return in_script and unicodedata.category(char).startswith(LETTER_CATEGORY_PREFIX)
