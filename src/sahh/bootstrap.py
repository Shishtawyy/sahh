"""Composition root: discovers language packs and fixer plugins."""

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from sahh.core.fixer import Fixer
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.language_pack import LanguagePack
from sahh.core.pack_registry import (
    DirectoryPackSource,
    LanguagePackRegistry,
    PackSource,
    entry_point_pack_sources,
)
from sahh.errors import PackSelectionError


@dataclass(frozen=True, slots=True)
class Services:
    """Registries shared by the user interfaces."""

    packs: LanguagePackRegistry
    fixers: FixerRegistry

    def create_fixer(self, fixer_id: str, pack_id: str | None = None) -> Fixer:
        """Create a fixer for the named pack, or for the only pack that supports it.

        Args:
            fixer_id: Identifier of the fixer plugin.
            pack_id: Identifier of the language pack, or None to pick the only compatible one.

        Returns:
            The configured fixer.

        Raises:
            PackNotFoundError: If ``pack_id`` names no loaded pack.
            PackSelectionError: If ``pack_id`` is None and not exactly one pack is compatible.
            FixerNotFoundError: If no fixer has identifier ``fixer_id``.
            CapabilityMismatchError: If the pack lacks the data the fixer needs.
        """
        pack = self.packs.get(pack_id) if pack_id is not None else self._only_pack_for(fixer_id)
        return self.fixers.create(fixer_id, pack)

    def _only_pack_for(self, fixer_id: str) -> LanguagePack:
        compatible = [
            pack for pack in self.packs.packs if fixer_id in self.fixers.compatible_fixer_ids(pack)
        ]
        if len(compatible) != 1:
            names = ", ".join(pack.pack_id for pack in compatible) or "none"
            message = f"choose a language pack for {fixer_id!r}; compatible packs: {names}"
            raise PackSelectionError(message)
        return compatible[0]


def build_services(pack_directories: Sequence[Path] = ()) -> Services:
    """Discover installed packs and fixers, with ``pack_directories`` taking precedence.

    Invalid packs and plugins are skipped and listed in the registries' ``rejected``.
    """
    sources: list[PackSource] = [
        *entry_point_pack_sources(),
        *(DirectoryPackSource(directory) for directory in pack_directories),
    ]
    return Services(LanguagePackRegistry.load(sources), FixerRegistry.from_entry_points())
