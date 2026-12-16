"""In-memory record of the fixes applied in this session."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from sahh.errors import InvalidHistoryCapacityError

# docs/adr/0006: the last 20 fixes, held in memory only.
DEFAULT_HISTORY_CAPACITY = 20


def _local_now() -> datetime:
    return datetime.now(UTC).astimezone()


class FixTarget(StrEnum):
    """Where a fix put its output, which decides how it can be undone (docs/adr/0021).

    Attributes:
        CLIPBOARD: The output replaced the clipboard content.
        IN_PLACE: The output was pasted into the focused window and the previous clipboard
            content put back.
    """

    CLIPBOARD = "clipboard"
    IN_PLACE = "in_place"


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
        target: Where the output went; only a clipboard fix can be restored on the clipboard.
    """

    fixer_id: str
    original: str
    fixed: str
    confidence: float
    target: FixTarget

    def __repr__(self) -> str:
        return (
            f"FixRecord(fixer_id={self.fixer_id!r}, confidence={self.confidence!r}, "
            f"original_length={len(self.original)}, fixed_length={len(self.fixed)}, "
            f"target={self.target!r})"
        )


@dataclass(frozen=True, slots=True, repr=False)
class RecordedFix:
    """A ``FixRecord`` paired with the wall-clock time it entered ``FixHistory``.

    Attributes:
        fix: The recorded fix.
        recorded_at: Timezone-aware timestamp when the fix was recorded.
    """

    fix: FixRecord
    recorded_at: datetime

    def __repr__(self) -> str:
        return f"RecordedFix(fix={self.fix!r}, recorded_at={self.recorded_at.isoformat()!r})"


class FixHistory:
    """Bounded list of recent fixes, newest first. Never persisted."""

    def __init__(
        self,
        capacity: int = DEFAULT_HISTORY_CAPACITY,
        clock: Callable[[], datetime] = _local_now,
    ) -> None:
        """Create an empty history.

        Args:
            capacity: Number of fixes kept; older ones are dropped.
            clock: Returns the current timezone-aware timestamp when a fix is recorded.

        Raises:
            InvalidHistoryCapacityError: If ``capacity`` is not positive.
        """
        if capacity < 1:
            message = f"history capacity must be positive, got {capacity}"
            raise InvalidHistoryCapacityError(message)
        self._records: deque[RecordedFix] = deque(maxlen=capacity)
        self._clock = clock

    def __len__(self) -> int:
        return len(self._records)

    def record(self, fix: FixRecord) -> None:
        """Add ``fix`` as the newest entry, dropping the oldest when full."""
        self._records.appendleft(RecordedFix(fix=fix, recorded_at=self._clock()))

    def entries(self) -> tuple[FixRecord, ...]:
        """Return every recorded fix, newest first."""
        return tuple(entry.fix for entry in self._records)

    def recorded_entries(self) -> tuple[RecordedFix, ...]:
        """Return every recorded fix paired with its timestamp, newest first."""
        return tuple(self._records)

    def latest(self) -> FixRecord | None:
        """Return the newest entry, if any."""
        return self._records[0].fix if self._records else None

    def find_by_output(self, text: str, fixer_id: str) -> FixRecord | None:
        """Return the newest entry of ``fixer_id`` whose fixed text is ``text``, if any."""
        return next(
            (
                entry.fix
                for entry in self._records
                if entry.fix.fixed == text and entry.fix.fixer_id == fixer_id
            ),
            None,
        )

    def clear(self) -> None:
        """Forget every entry."""
        self._records.clear()
