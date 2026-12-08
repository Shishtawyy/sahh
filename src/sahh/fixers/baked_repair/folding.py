"""Folding of presentation forms back to logical letters."""

import unicodedata
from typing import Final

from sahh.core.script import Script

# NFKC maps every presentation form to its base letters, and expands ligatures in logical
# order. It is applied per character, and only to letters, so that compatibility characters
# outside the script's presentation blocks, such as Latin ligatures or full-width digits, and
# symbols inside them, such as U+FDFD (bismillah) or the rial sign, survive.
FOLDING_FORM: Final = "NFKC"


def fold_presentation_forms(line: str, script: Script) -> str:
    """Replace the script's presentation forms in ``line`` with their logical letters."""
    return "".join(
        unicodedata.normalize(FOLDING_FORM, char) if _is_letter_form(char, script) else char
        for char in line
    )


def _is_letter_form(char: str, script: Script) -> bool:
    return script.is_presentation_form(char) and script.is_script_letter(char)
