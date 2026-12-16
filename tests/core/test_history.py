from datetime import UTC, datetime, timedelta

import pytest

from sahh.core.history import (
    DEFAULT_HISTORY_CAPACITY,
    FixHistory,
    FixRecord,
    FixTarget,
    RecordedFix,
)
from sahh.errors import InvalidHistoryCapacityError


def _record(number: int) -> FixRecord:
    return FixRecord("upper", f"text {number}", f"TEXT {number}", 0.9, FixTarget.CLIPBOARD)


def test_lists_entries_newest_first() -> None:
    history = FixHistory()
    for number in range(3):
        history.record(_record(number))
    assert history.entries() == (_record(2), _record(1), _record(0))
    assert history.latest() == _record(2)
    assert len(history) == 3


def test_keeps_only_the_last_twenty_fixes_by_default() -> None:
    history = FixHistory()
    for number in range(25):
        history.record(_record(number))
    assert DEFAULT_HISTORY_CAPACITY == 20
    assert len(history) == 20
    assert history.entries()[-1] == _record(5)


def test_an_empty_history_has_no_latest_fix() -> None:
    assert FixHistory().latest() is None


def test_finds_the_newest_fix_that_produced_a_text() -> None:
    history = FixHistory()
    first = FixRecord("upper", "a", "A", 0.9, FixTarget.CLIPBOARD)
    second = FixRecord("other", "b", "A", 0.7, FixTarget.CLIPBOARD)
    history.record(first)
    history.record(second)
    assert history.find_by_output("A", "other") == second
    assert history.find_by_output("A", "upper") == first
    assert history.find_by_output("missing", "upper") is None


def test_finds_only_fixes_of_the_given_fixer() -> None:
    history = FixHistory()
    history.record(FixRecord("upper", "a", "A", 0.9, FixTarget.CLIPBOARD))
    assert history.find_by_output("A", "lower") is None


def test_clear_forgets_every_fix() -> None:
    history = FixHistory()
    history.record(_record(1))
    history.clear()
    assert history.entries() == ()


@pytest.mark.parametrize("capacity", [0, -1])
def test_capacity_must_be_positive(capacity: int) -> None:
    with pytest.raises(InvalidHistoryCapacityError, match="capacity must be positive"):
        FixHistory(capacity)


def test_record_representation_never_shows_text() -> None:
    record = FixRecord("upper", "secret password", "SECRET PASSWORD", 0.9, FixTarget.CLIPBOARD)
    shown = repr(record)
    assert "secret" not in shown.lower()
    assert "upper" in shown
    assert "15" in shown


def test_recorded_entries_preserve_timestamps_newest_first_and_hide_text_in_repr() -> None:
    base = datetime(2026, 12, 16, 14, 5, tzinfo=UTC)
    ticks = iter([base, base + timedelta(minutes=3)])
    history = FixHistory(clock=lambda: next(ticks))

    first = FixRecord("baked_repair", "secret one", "SECRET ONE", 0.95, FixTarget.CLIPBOARD)
    second = FixRecord("layout_swap", "secret two", "SECRET TWO", 1.0, FixTarget.IN_PLACE)
    history.record(first)
    history.record(second)

    recorded = history.recorded_entries()
    assert recorded == (
        RecordedFix(fix=second, recorded_at=base + timedelta(minutes=3)),
        RecordedFix(fix=first, recorded_at=base),
    )
    assert history.entries() == (second, first)
    assert "secret" not in repr(recorded[0]).lower()
    assert "2026-12-16T14:08:00" in repr(recorded[0])


def test_default_history_clock_produces_timezone_aware_timestamps() -> None:
    history = FixHistory()
    history.record(_record(1))
    recorded = history.recorded_entries()
    assert len(recorded) == 1
    assert recorded[0].recorded_at.tzinfo is not None


def test_record_representation_names_where_the_fix_went() -> None:
    record = FixRecord("upper", "secret", "SECRET", 0.9, FixTarget.IN_PLACE)
    assert "target=<FixTarget.IN_PLACE" in repr(record)
