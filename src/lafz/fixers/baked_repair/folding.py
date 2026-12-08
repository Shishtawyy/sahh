"""Folding of presentation forms back to logical letters."""

import unicodedata
from typing import Final

from lafz.core.script import Script

# NFKC maps every presentation form to its base letters, and expands ligatures in logical
# order. It is applied per character so that compatibility characters outside the script's
# presentation blocks, such as Latin ligatures or full-width digits, survive.
FOLDING_FORM: Final = "NFKC"


def fold_presentation_forms(line: str, script: Script) -> str:
    """Replace the script's presentation forms in ``line`` with their logical letters."""
    return "".join(
        unicodedata.normalize(FOLDING_FORM, char) if script.is_presentation_form(char) else char
        for char in line
    )
