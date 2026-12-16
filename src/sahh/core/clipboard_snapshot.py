"""Platform-neutral copy of everything on the clipboard, kept to put it back afterwards."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ClipboardEntry:
    """The bytes of one clipboard format.

    Attributes:
        format_id: Identifier of the format when it was captured. Identifiers of registered
            formats differ between sessions, so only a predefined one is meaningful on its own.
        format_name: Name of a registered format, which identifies it across sessions; ``None``
            for a predefined format, which the identifier identifies.
        data: The content of the format.
    """

    format_id: int
    format_name: str | None
    data: bytes


@dataclass(frozen=True, slots=True)
class ClipboardSnapshot:
    """Clipboard content as entries in the order the source offered its formats.

    The order is the source's priority order, so it is kept when the snapshot is restored.
    Only the backend that produced a snapshot interprets its entries.
    """

    entries: tuple[ClipboardEntry, ...] = ()

    @property
    def is_empty(self) -> bool:
        """Whether the clipboard held nothing that a snapshot can carry."""
        return not self.entries
