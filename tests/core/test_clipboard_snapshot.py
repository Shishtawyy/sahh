import dataclasses

import pytest

from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot

PREDEFINED_ENTRY = ClipboardEntry(format_id=8, format_name=None, data=b"\x28\x00")
REGISTERED_ENTRY = ClipboardEntry(format_id=0xC123, format_name="PNG", data=b"\x89PNG")


def test_a_snapshot_without_entries_is_empty() -> None:
    assert ClipboardSnapshot().is_empty
    assert ClipboardSnapshot().entries == ()


def test_a_snapshot_with_entries_is_not_empty() -> None:
    assert not ClipboardSnapshot((PREDEFINED_ENTRY,)).is_empty


def test_snapshots_with_the_same_entries_are_equal() -> None:
    first = ClipboardSnapshot((PREDEFINED_ENTRY, REGISTERED_ENTRY))
    second = ClipboardSnapshot((PREDEFINED_ENTRY, REGISTERED_ENTRY))
    assert first == second
    assert first != ClipboardSnapshot((REGISTERED_ENTRY, PREDEFINED_ENTRY))


def test_snapshots_and_entries_are_immutable() -> None:
    snapshot = ClipboardSnapshot((PREDEFINED_ENTRY,))
    with pytest.raises(dataclasses.FrozenInstanceError):
        snapshot.entries = ()  # type: ignore[misc]
    with pytest.raises(dataclasses.FrozenInstanceError):
        PREDEFINED_ENTRY.data = b""  # type: ignore[misc]
