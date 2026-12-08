"""In-memory record of the fixes applied in this session."""

from collections import deque
from dataclasses import dataclass

from lafz.errors import InvalidHistoryCapacityError

# docs/adr/0006: the last 20 fixes, held in memory only.
DEFAULT_HISTORY_CAPACITY = 20


@dataclass(frozen=True, slots=True, repr=False)
class FixRecord:
    """One applied fix.

    The representation shows lengths instead of text, so that a record which reaches a log
    or a traceback never discloses clipboard content (docs/adr/0006).

    Attributes:
        fixer_id: Identifier of the fixer that made the change.
        original: Text before the fix.
        fixed: Text after the fix.
        confidence: Detection confidence that led to the fix.
    """

    fixer_id: str
    original: str
    fixed: str
    confidence: float

    def __repr__(self) -> str:
        return (
            f"FixRecord(fixer_id={self.fixer_id!r}, confidence={self.confidence!r}, "
            f"original_length={len(self.original)}, fixed_length={len(self.fixed)})"
        )


class FixHistory:
    """Bounded list of recent fixes, newest first. Never persisted."""

    def __init__(self, capacity: int = DEFAULT_HISTORY_CAPACITY) -> None:
        """Create an empty history.

        Args:
            capacity: Number of fixes kept; older ones are dropped.

        Raises:
            InvalidHistoryCapacityError: If ``capacity`` is not positive.
        """
        if capacity < 1:
            message = f"history capacity must be positive, got {capacity}"
            raise InvalidHistoryCapacityError(message)
        self._records: deque[FixRecord] = deque(maxlen=capacity)

    def __len__(self) -> int:
        return len(self._records)

    def record(self, fix: FixRecord) -> None:
        """Add ``fix`` as the newest entry, dropping the oldest when full."""
        self._records.appendleft(fix)

    def entries(self) -> tuple[FixRecord, ...]:
        """Return every entry, newest first."""
        return tuple(self._records)

    def latest(self) -> FixRecord | None:
        """Return the newest entry, if any."""
        return self._records[0] if self._records else None

    def find_by_output(self, text: str, fixer_id: str) -> FixRecord | None:
        """Return the newest entry of ``fixer_id`` whose fixed text is ``text``, if any."""
        return next(
            (fix for fix in self._records if fix.fixed == text and fix.fixer_id == fixer_id),
            None,
        )

    def clear(self) -> None:
        """Forget every entry."""
        self._records.clear()
