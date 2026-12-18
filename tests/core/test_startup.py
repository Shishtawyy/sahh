import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.ports import StartupRegistry
from sahh.core.startup import StartupService, launch_command
from sahh.errors import StartupRegistrationError
from tests.core.fakes import FakeStartupRegistry

COMMAND = r'"C:\Users\Ada\AppData\Local\Programs\Sahh\sahh-tray.exe"'


def test_the_fake_registry_is_a_startup_registry() -> None:
    assert isinstance(FakeStartupRegistry(), StartupRegistry)


def test_a_frozen_executable_is_quoted_for_the_run_key() -> None:
    assert launch_command(r"C:\Program Files\Sahh\sahh-tray.exe", frozen=True) == (
        r'"C:\Program Files\Sahh\sahh-tray.exe"'
    )


def test_a_source_run_has_no_command() -> None:
    assert launch_command(r"C:\Python\python.exe", frozen=False) is None


def test_an_empty_executable_has_no_command() -> None:
    assert launch_command("", frozen=True) is None


def test_enabling_writes_the_command_when_none_is_stored() -> None:
    registry = FakeStartupRegistry()

    StartupService(registry, COMMAND).apply(enabled=True)

    assert registry.stored == COMMAND


def test_enabling_rewrites_a_command_that_names_another_path() -> None:
    registry = FakeStartupRegistry(stored=r'"D:\Old\sahh-tray.exe"')

    StartupService(registry, COMMAND).apply(enabled=True)

    assert registry.stored == COMMAND
    assert registry.writes == [COMMAND]


def test_enabling_leaves_a_matching_command_alone() -> None:
    registry = FakeStartupRegistry(stored=COMMAND)

    StartupService(registry, COMMAND).apply(enabled=True)

    assert registry.writes == []


def test_disabling_removes_the_stored_command() -> None:
    registry = FakeStartupRegistry(stored=COMMAND)

    StartupService(registry, COMMAND).apply(enabled=False)

    assert registry.stored is None
    assert registry.writes == [None]


def test_disabling_without_a_stored_command_writes_nothing() -> None:
    registry = FakeStartupRegistry()

    StartupService(registry, COMMAND).apply(enabled=False)

    assert registry.writes == []


def test_a_source_run_never_writes_an_entry() -> None:
    registry = FakeStartupRegistry()
    service = StartupService(registry, None)

    service.apply(enabled=True)

    assert not service.available
    assert registry.writes == []


def test_a_source_run_still_removes_an_entry_when_disabled() -> None:
    registry = FakeStartupRegistry(stored=COMMAND)

    StartupService(registry, None).apply(enabled=False)

    assert registry.stored is None


def test_a_registry_failure_reaches_the_caller() -> None:
    registry = FakeStartupRegistry(error=StartupRegistrationError("access denied"))

    with pytest.raises(StartupRegistrationError, match="access denied"):
        StartupService(registry, COMMAND).apply(enabled=True)


@given(st.lists(st.booleans(), min_size=1, max_size=12), st.one_of(st.none(), st.just(COMMAND)))
def test_the_entry_always_follows_the_last_choice_and_is_never_rewritten_needlessly(
    choices: list[bool], initial: str | None
) -> None:
    registry = FakeStartupRegistry(stored=initial)
    service = StartupService(registry, COMMAND)

    for enabled in choices:
        service.apply(enabled=enabled)

    assert registry.stored == (COMMAND if choices[-1] else None)
    state = initial
    changes = 0
    for enabled in choices:
        wanted = COMMAND if enabled else None
        if wanted != state:
            changes += 1
            state = wanted
    assert len(registry.writes) == changes
