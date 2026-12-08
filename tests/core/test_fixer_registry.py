import logging
from importlib.metadata import EntryPoint

import pytest

from sahh.core.fixer import Fixer, FixerFactory
from sahh.core.fixer_registry import FixerRegistry
from sahh.errors import (
    CapabilityMismatchError,
    DuplicateFixerError,
    FixerError,
    FixerNotFoundError,
)
from tests.core.fakes import UppercaseFactory, UppercaseFixer, make_pack

FIXER_GROUP = "sahh.fixers"


def test_fakes_satisfy_the_protocols() -> None:
    assert isinstance(UppercaseFactory(), FixerFactory)
    assert isinstance(UppercaseFixer(), Fixer)


def test_creates_fixer_for_pack_with_required_capabilities() -> None:
    registry = FixerRegistry([UppercaseFactory()])
    fixer = registry.create("upper", make_pack("case"))
    assert fixer.fix("abc") == "ABC"


def test_rejects_pack_missing_capabilities() -> None:
    registry = FixerRegistry([UppercaseFactory()])
    with pytest.raises(CapabilityMismatchError, match="'case'"):
        registry.create("upper", make_pack())


def test_lists_fixers_compatible_with_a_pack() -> None:
    registry = FixerRegistry([UppercaseFactory(), UppercaseFactory("plain", frozenset())])
    assert registry.fixer_ids == ("plain", "upper")
    assert registry.compatible_fixer_ids(make_pack()) == ("plain",)
    assert registry.compatible_fixer_ids(make_pack("case")) == ("plain", "upper")


def test_unknown_fixer_raises_lookup_error() -> None:
    with pytest.raises(FixerNotFoundError, match="'missing'"):
        FixerRegistry([]).create("missing", make_pack())
    assert issubclass(FixerNotFoundError, LookupError)
    assert issubclass(FixerNotFoundError, FixerError)


def test_duplicate_fixer_ids_are_rejected_on_construction() -> None:
    with pytest.raises(DuplicateFixerError, match="'upper'"):
        FixerRegistry([UppercaseFactory(), UppercaseFactory()])


@pytest.mark.parametrize(
    ("value", "reason"),
    [
        ("sahh_missing_fixer_module:Factory", "cannot be loaded"),
        ("sahh.core.detection:Detection", "cannot be loaded"),
        ("sahh.core.detection:MIN_CONFIDENCE", "is not a fixer factory"),
    ],
)
def test_broken_entry_points_are_rejected_with_a_log(
    value: str, reason: str, caplog: pytest.LogCaptureFixture
) -> None:
    entry_point = EntryPoint(name="broken", value=value, group=FIXER_GROUP)
    with caplog.at_level(logging.WARNING):
        registry = FixerRegistry.from_entry_points(entry_points=[entry_point])
    assert registry.fixer_ids == ()
    assert reason in registry.rejected[0].reason
    assert "rejected" in caplog.text


def test_duplicate_entry_points_keep_the_first() -> None:
    entry_points = [
        EntryPoint(name=name, value="tests.core.fakes:UppercaseFactory", group=FIXER_GROUP)
        for name in ("first", "second")
    ]
    registry = FixerRegistry.from_entry_points(entry_points=entry_points)
    assert registry.fixer_ids == ("upper",)
    assert "entry point 'second'" in registry.rejected[0].source


def test_factory_failing_on_construction_is_rejected() -> None:
    entry_point = EntryPoint(
        name="failing", value="tests.core.fakes:FailingFactory", group=FIXER_GROUP
    )
    registry = FixerRegistry.from_entry_points(FIXER_GROUP, [entry_point])
    assert registry.fixer_ids == ()
    assert "faulty plugin" in registry.rejected[0].reason
