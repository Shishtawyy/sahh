"""Plugin contracts for text fixers."""

from typing import Protocol, runtime_checkable

from lafz.core.detection import Detection
from lafz.core.language_pack import LanguagePack


@runtime_checkable
class Fixer(Protocol):
    """Detects and repairs one kind of text defect for one language pack.

    Implementations are pure, total and deterministic: ``fix`` never raises on any string and
    returns its input unchanged where no defect is evident.
    """

    @property
    def fixer_id(self) -> str:
        """Stable identifier shared with the factory that created the fixer."""
        ...

    def detect(self, text: str) -> Detection:
        """Return how confident the fixer is that ``text`` carries its defect."""
        ...

    def fix(self, text: str) -> str:
        """Return ``text`` with the defect repaired."""
        ...


@runtime_checkable
class FixerFactory(Protocol):
    """Entry-point object that creates fixers configured by a language pack."""

    @property
    def fixer_id(self) -> str:
        """Stable identifier, unique across installed plugins."""
        ...

    @property
    def required_capabilities(self) -> frozenset[str]:
        """Pack capabilities the fixer needs data for."""
        ...

    def create(self, pack: LanguagePack) -> Fixer:
        """Return a fixer configured by ``pack``."""
        ...
