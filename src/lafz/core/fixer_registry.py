"""Discovery of fixer plugins and their pairing with language packs."""

import logging
from collections.abc import Iterable, Sequence
from importlib.metadata import EntryPoint, entry_points

from lafz.core.fixer import Fixer, FixerFactory
from lafz.core.language_pack import LanguagePack
from lafz.core.rejection import Rejection
from lafz.errors import (
    CapabilityMismatchError,
    DuplicateFixerError,
    FixerNotFoundError,
    PluginLoadError,
)

FIXER_ENTRY_POINT_GROUP = "lafz.fixers"

logger = logging.getLogger(__name__)


def _load_factory(entry_point: EntryPoint) -> FixerFactory:
    label = f"entry point '{entry_point.name}'"
    try:
        target = entry_point.load()
        factory = target() if isinstance(target, type) else target
    except Exception as error:
        # Third-party code may fail in any way at import or construction; one faulty plugin
        # must not disable the others.
        message = f"{label} cannot be loaded: {error}"
        raise PluginLoadError(message) from error
    if not isinstance(factory, FixerFactory):
        message = f"{label} is not a fixer factory"
        raise PluginLoadError(message)
    return factory


class FixerRegistry:
    """Immutable set of fixer factories keyed by identifier."""

    def __init__(
        self, factories: Iterable[FixerFactory], rejected: Sequence[Rejection] = ()
    ) -> None:
        """Index ``factories`` by identifier.

        Raises:
            DuplicateFixerError: If two factories share an identifier.
        """
        self._factories: dict[str, FixerFactory] = {}
        for factory in factories:
            if factory.fixer_id in self._factories:
                message = f"fixer {factory.fixer_id!r} is registered twice"
                raise DuplicateFixerError(message)
            self._factories[factory.fixer_id] = factory
        self._rejected = tuple(rejected)

    @classmethod
    def from_entry_points(
        cls,
        group: str = FIXER_ENTRY_POINT_GROUP,
        entry_points: Iterable[EntryPoint] | None = None,
    ) -> "FixerRegistry":
        """Load every fixer factory advertised in ``group``.

        Broken plugins and duplicate identifiers are logged and listed in ``rejected``
        instead of failing; the first plugin to claim an identifier wins.

        Args:
            group: Entry point group to scan.
            entry_points: Explicit entry points to load instead of scanning ``group``.

        Returns:
            The populated registry.
        """
        candidates = _installed(group) if entry_points is None else tuple(entry_points)
        factories: dict[str, FixerFactory] = {}
        rejected: list[Rejection] = []
        for entry_point in candidates:
            source = f"entry point '{entry_point.name}'"
            try:
                factory = _load_factory(entry_point)
            except PluginLoadError as error:
                _reject(rejected, source, str(error))
                continue
            if factory.fixer_id in factories:
                _reject(rejected, source, f"{source} duplicates fixer {factory.fixer_id!r}")
                continue
            factories[factory.fixer_id] = factory
        return cls(factories.values(), rejected)

    @property
    def fixer_ids(self) -> tuple[str, ...]:
        """Registered identifiers in sorted order."""
        return tuple(sorted(self._factories))

    @property
    def rejected(self) -> tuple[Rejection, ...]:
        """Plugins that failed to load."""
        return self._rejected

    def compatible_fixer_ids(self, pack: LanguagePack) -> tuple[str, ...]:
        """Return identifiers of fixers whose requirements ``pack`` satisfies."""
        return tuple(
            fixer_id
            for fixer_id in self.fixer_ids
            if pack.supports(self._factories[fixer_id].required_capabilities)
        )

    def create(self, fixer_id: str, pack: LanguagePack) -> Fixer:
        """Create the fixer ``fixer_id`` configured by ``pack``.

        Raises:
            FixerNotFoundError: If no factory has that identifier.
            CapabilityMismatchError: If ``pack`` lacks a required capability.
        """
        try:
            factory = self._factories[fixer_id]
        except KeyError as error:
            message = f"no fixer with identifier {fixer_id!r}"
            raise FixerNotFoundError(message) from error
        missing = factory.required_capabilities - pack.capabilities
        if missing:
            message = (
                f"pack {pack.pack_id!r} lacks capabilities {sorted(missing)} "
                f"required by fixer {fixer_id!r}"
            )
            raise CapabilityMismatchError(message)
        return factory.create(pack)


def _reject(rejected: list[Rejection], source: str, reason: str) -> None:
    logger.warning("Fixer plugin rejected: %s", reason)
    rejected.append(Rejection(source, reason))


def _installed(group: str) -> tuple[EntryPoint, ...]:
    return tuple(entry_points(group=group))
