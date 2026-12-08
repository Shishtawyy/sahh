"""Key-by-key retyping of text from one keyboard layout onto another."""

import re

from sahh.core.layout import KeyboardLayout


class LayoutConversion:
    """Retypes text written on a source layout as the same keys produce on a target layout.

    Outputs of several code points, such as the lam-alef keys of Arabic layouts, are matched
    longest first so that a ligature key is never read as two separate keys. Characters the
    source layout does not type, or whose key the target layout leaves empty, pass through.
    """

    def __init__(self, source: KeyboardLayout, target: KeyboardLayout) -> None:
        """Create a conversion.

        Args:
            source: Layout the text was typed on.
            target: Layout whose output for the same keys replaces it.
        """
        self._source = source
        self._target = target
        self._replacements = _replacements(source, target)
        self._pattern = _alternation(self._replacements)

    @property
    def source(self) -> KeyboardLayout:
        """Layout the text was typed on."""
        return self._source

    @property
    def target(self) -> KeyboardLayout:
        """Layout whose output replaces the source output."""
        return self._target

    def convert(self, text: str) -> str:
        """Return ``text`` as typed with the same keys on the target layout."""
        if self._pattern is None:
            return text
        return self._pattern.sub(lambda match: self._replacements[match.group()], text)


def _replacements(source: KeyboardLayout, target: KeyboardLayout) -> dict[str, str]:
    replacements: dict[str, str] = {}
    # Strokes come in key order, so an output that two keys type follows the first key, which
    # keeps the conversion deterministic.
    for stroke, output in source.items():
        replacement = target.output(stroke)
        if replacement is not None:
            replacements.setdefault(output, replacement)
    return replacements


def _alternation(replacements: dict[str, str]) -> re.Pattern[str] | None:
    if not replacements:
        return None
    longest_first = sorted(replacements, key=len, reverse=True)
    return re.compile("|".join(re.escape(output) for output in longest_first))
