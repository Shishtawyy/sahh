"""Swapping of text between the two keyboard layouts a language pack pairs."""

from lafz.core.detection import Detection
from lafz.core.language_pack import LanguagePack
from lafz.core.layout import KeyboardLayout
from lafz.errors import CapabilityMismatchError
from lafz.fixers.layout_swap.conversion import LayoutConversion

FIXER_ID = "layout_swap"
REQUIRED_CAPABILITY = "layout_swap"


class LayoutSwapFixer:
    """Converts text to the other layout of a pair, deciding the direction from the text.

    The source layout is the one that more of the text's characters belong to exclusively;
    characters both layouts type, such as digits, carry no evidence. Detection reports how
    much of the text the conversion would change, not whether the text was mistyped: text
    written correctly in either layout converts just as fully. The fixer is therefore meant
    to run when the user asks for it, never as automatic clipboard repair.
    """

    def __init__(self, first: KeyboardLayout, second: KeyboardLayout) -> None:
        """Create a fixer.

        Args:
            first: One layout of the pair.
            second: The other layout of the pair.
        """
        self._forward = LayoutConversion(first, second)
        self._backward = LayoutConversion(second, first)
        first_characters = _characters(first)
        second_characters = _characters(second)
        self._first_only = first_characters - second_characters
        self._second_only = second_characters - first_characters

    @property
    def fixer_id(self) -> str:
        """Identifier shared with ``LayoutSwapFactory``."""
        return FIXER_ID

    def detect(self, text: str) -> Detection:
        """Return the share of the text that marks one layout as its source."""
        first_count, second_count = self._exclusive_counts(text)
        if first_count == second_count:
            if first_count == 0:
                return Detection.none("no characters belong to only one layout")
            return Detection.none("text mixes both layouts evenly")
        conversion = self._conversion(first_count, second_count)
        majority = max(first_count, second_count)
        minority = min(first_count, second_count)
        visible = sum(not char.isspace() for char in text)
        reason = (
            f"{majority} of {visible} characters belong only to layout "
            f"{conversion.source.layout_id!r}"
        )
        return Detection((majority - minority) / visible, reason)

    def fix(self, text: str) -> str:
        """Return ``text`` retyped on the other layout, or unchanged if no layout dominates."""
        first_count, second_count = self._exclusive_counts(text)
        if first_count == second_count:
            return text
        return self._conversion(first_count, second_count).convert(text)

    def _exclusive_counts(self, text: str) -> tuple[int, int]:
        # Whitespace is left out of the evidence as it is left out of the total, so a layout
        # that types a no-break space cannot push the confidence past 1.
        visible = [char for char in text if not char.isspace()]
        first_count = sum(char in self._first_only for char in visible)
        second_count = sum(char in self._second_only for char in visible)
        return first_count, second_count

    def _conversion(self, first_count: int, second_count: int) -> LayoutConversion:
        return self._forward if first_count > second_count else self._backward


class LayoutSwapFactory:
    """Entry-point factory for ``LayoutSwapFixer``."""

    @property
    def fixer_id(self) -> str:
        """Identifier of the fixers this factory creates."""
        return FIXER_ID

    @property
    def required_capabilities(self) -> frozenset[str]:
        """Pack capability that declares the pair of layouts to swap between."""
        return frozenset({REQUIRED_CAPABILITY})

    def create(self, pack: LanguagePack) -> LayoutSwapFixer:
        """Return a fixer for the layout pair of ``pack``.

        Raises:
            CapabilityMismatchError: If ``pack`` names no layouts to swap.
        """
        if pack.swap_layouts is None:
            message = f"language pack {pack.pack_id!r} names no layouts to swap"
            raise CapabilityMismatchError(message)
        first, second = pack.swap_layouts
        return LayoutSwapFixer(first, second)


def _characters(layout: KeyboardLayout) -> frozenset[str]:
    return frozenset(char for _, output in layout.items() for char in output)
