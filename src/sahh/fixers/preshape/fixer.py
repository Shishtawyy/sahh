"""Pre-shaping of Arabic-script text into presentation forms, optionally in visual order."""

import textwrap
from enum import StrEnum

from sahh.core.detection import Detection
from sahh.core.language_pack import LanguagePack
from sahh.core.script import Script
from sahh.errors import InvalidWrapWidthError, MissingShapingDataError
from sahh.fixers.common.bidi import reorder_and_mirror
from sahh.fixers.common.lines import split_line_ending, split_lines
from sahh.fixers.preshape.shaper import Shaper, move_marks_before_bases

FIXER_ID = "preshape"
REQUIRED_CAPABILITY = "preshape"
DEFAULT_LINE_BREAK = "\n"


class ShapingMode(StrEnum):
    """How shaped text is laid out for the receiving application."""

    SHAPE_AND_REVERSE = "shape_and_reverse"
    """Visual order, for engines that implement neither shaping nor bidi."""

    SHAPE_ONLY = "shape_only"
    """Logical order, for engines that implement bidi but not shaping."""


class PreshapeFixer:
    """Replaces letters with their contextual presentation forms, line by line.

    Detection reports how much of the text is still unshaped, not whether the receiving
    application needs shaped text, so the fixer is meant to run when the user asks for it.
    """

    def __init__(
        self,
        script: Script,
        mode: ShapingMode = ShapingMode.SHAPE_AND_REVERSE,
        wrap_width: int | None = None,
    ) -> None:
        """Create a fixer.

        Args:
            script: Script whose letters are counted and whose bracket pairs are mirrored.
            mode: Layout of the shaped text.
            wrap_width: Maximum line length in characters of logical text, or ``None`` to keep
                lines as they are. Words are never split.

        Raises:
            InvalidWrapWidthError: If ``wrap_width`` is not positive.
            MissingShapingDataError: If ``script`` has no shaping data.
        """
        if wrap_width is not None and wrap_width < 1:
            message = f"wrap width must be positive, got {wrap_width}"
            raise InvalidWrapWidthError(message)
        if script.shaping is None:
            message = f"script {script.script_id!r} has no shaping data"
            raise MissingShapingDataError(message)
        self._script = script
        self._mode = mode
        self._wrap_width = wrap_width
        self._shaper = Shaper(script.shaping)
        # Letters without presentation forms, such as tatweel, stay as they are after shaping;
        # counting them as unshaped would reverse an already shaped line on every run.
        self._shapeable = frozenset(script.shaping.forms)

    @property
    def fixer_id(self) -> str:
        """Identifier shared with ``PreshapeFactory``."""
        return FIXER_ID

    def detect(self, text: str) -> Detection:
        """Return the share of the script letters that still need their presentation forms."""
        letters = [char for char in text if self._script.is_script_letter(char)]
        unshaped = sum(self._is_unshaped(char) for char in letters)
        if unshaped == 0:
            return Detection.none("no unshaped script letters")
        reason = f"{unshaped} of {len(letters)} script letters are unshaped"
        return Detection(unshaped / len(letters), reason)

    def fix(self, text: str) -> str:
        """Return ``text`` shaped line by line, keeping its line endings.

        Lines without unshaped script letters are returned unchanged, so text that is already
        shaped, or written in another script, is never reordered a second time.
        """
        return "".join(self._fix_line(line) for line in split_lines(text))

    def _is_unshaped(self, char: str) -> bool:
        return char in self._shapeable

    def _fix_line(self, line: str) -> str:
        body, ending = split_line_ending(line)
        if not any(self._is_unshaped(char) for char in body):
            return line
        segments = self._wrap(body)
        line_break = ending or DEFAULT_LINE_BREAK
        return line_break.join(self._shape(segment) for segment in segments) + ending

    def _wrap(self, body: str) -> list[str]:
        if self._wrap_width is None or len(body) <= self._wrap_width:
            return [body]
        # Splitting a word would shape its halves as two words, with the wrong joining forms.
        return textwrap.wrap(
            body, self._wrap_width, break_long_words=False, break_on_hyphens=False
        ) or [body]

    def _shape(self, segment: str) -> str:
        shaped = self._shaper.shape(segment)
        if self._mode is ShapingMode.SHAPE_ONLY:
            return shaped
        # In visual order a combining mark must follow its letter for engines that attach it
        # to the preceding glyph; moving it before the reversal puts it there (UAX #9, L3).
        moved = move_marks_before_bases(shaped, self._shaper.table)
        return reorder_and_mirror(moved, self._script.mirrored_pairs)


class PreshapeFactory:
    """Entry-point factory for ``PreshapeFixer``.

    The entry point creates it with the default mode and no wrapping; applications construct
    it with the user's settings.
    """

    def __init__(
        self,
        mode: ShapingMode = ShapingMode.SHAPE_AND_REVERSE,
        wrap_width: int | None = None,
    ) -> None:
        """Create a factory.

        Args:
            mode: Layout of the shaped text.
            wrap_width: Maximum line length in characters, or ``None`` to keep lines.
        """
        self._mode = mode
        self._wrap_width = wrap_width

    @property
    def fixer_id(self) -> str:
        """Identifier of the fixers this factory creates."""
        return FIXER_ID

    @property
    def required_capabilities(self) -> frozenset[str]:
        """Pack capability that declares the script can be shaped."""
        return frozenset({REQUIRED_CAPABILITY})

    def create(self, pack: LanguagePack) -> PreshapeFixer:
        """Return a fixer for the script of ``pack``."""
        return PreshapeFixer(pack.script, self._mode, self._wrap_width)
