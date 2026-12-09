"""Language-pack model populated from pack data."""

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from sahh.core.layout import KeyboardLayout
from sahh.core.letter_order import LetterOrderModel
from sahh.core.script import Script


@dataclass(frozen=True, slots=True)
class LanguagePack:
    """Data that configures fixers for one language.

    Attributes:
        pack_id: BCP 47 language tag.
        names: Display names keyed by BCP 47 language tag.
        script: Writing system the language uses.
        capabilities: Features the pack provides data for; fixer factories require them.
        swap_layouts: The two keyboard layouts that wrong-layout conversion swaps between, or
            None if the pack provides none.
        letter_order: Letter statistics that tell visual from logical order in lines without
            presentation forms, or None if the pack provides none.
    """

    pack_id: str
    names: Mapping[str, str]
    script: Script
    capabilities: frozenset[str]
    swap_layouts: tuple[KeyboardLayout, KeyboardLayout] | None = None
    letter_order: LetterOrderModel | None = None

    def __post_init__(self) -> None:
        # Frozen dataclasses do not freeze mutable containers handed to them.
        object.__setattr__(self, "names", MappingProxyType(dict(self.names)))

    def supports(self, required: frozenset[str]) -> bool:
        """Return whether the pack provides every capability in ``required``."""
        return required <= self.capabilities

    def name_in(self, language: str) -> str:
        """Return the display name in ``language``, or the pack identifier if absent."""
        return self.names.get(language, self.pack_id)
