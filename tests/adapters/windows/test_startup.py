from collections.abc import Callable

import pytest

from sahh.adapters.windows.startup import (
    RUN_VALUE_NAME,
    STARTUP_TASK_ID,
    PackagedStartupRegistry,
    StartupTaskState,
    WindowsStartupRegistry,
    select_startup,
)
from sahh.core.ports import StartupRegistry
from sahh.core.startup import StartupService
from sahh.errors import StartupBlockedError, StartupRegistrationError

COMMAND = r'"C:\Users\Ada\AppData\Local\Programs\Sahh\sahh-tray.exe"'


class FakeRunKeyApi:
    def __init__(self, values: dict[str, str] | None = None, error: OSError | None = None) -> None:
        self.values = dict(values or {})
        self.error = error

    def read_value(self, name: str) -> str | None:
        self._fail_if_asked()
        return self.values.get(name)

    def write_value(self, name: str, data: str) -> None:
        self._fail_if_asked()
        self.values[name] = data

    def delete_value(self, name: str) -> None:
        self._fail_if_asked()
        self.values.pop(name, None)

    def _fail_if_asked(self) -> None:
        if self.error is not None:
            raise self.error


def test_satisfies_the_startup_registry_port() -> None:
    assert isinstance(WindowsStartupRegistry(FakeRunKeyApi()), StartupRegistry)


def test_the_value_is_named_after_the_product() -> None:
    assert RUN_VALUE_NAME == "Sahh"


def test_a_written_command_is_read_back() -> None:
    api = FakeRunKeyApi()
    registry = WindowsStartupRegistry(api)

    registry.set_command(COMMAND)

    assert api.values == {RUN_VALUE_NAME: COMMAND}
    assert registry.command() == COMMAND


def test_a_missing_entry_reads_as_none() -> None:
    assert WindowsStartupRegistry(FakeRunKeyApi()).command() is None


def test_removing_deletes_only_the_sahh_value() -> None:
    api = FakeRunKeyApi({RUN_VALUE_NAME: COMMAND, "Other": "other.exe"})

    WindowsStartupRegistry(api).remove()

    assert api.values == {"Other": "other.exe"}


def _read(registry: WindowsStartupRegistry) -> None:
    registry.command()


def _write(registry: WindowsStartupRegistry) -> None:
    registry.set_command(COMMAND)


def _delete(registry: WindowsStartupRegistry) -> None:
    registry.remove()


@pytest.mark.parametrize("operation", [_read, _write, _delete])
def test_an_operating_system_error_becomes_a_startup_registration_error(
    operation: Callable[[WindowsStartupRegistry], None],
) -> None:
    registry = WindowsStartupRegistry(FakeRunKeyApi(error=PermissionError("denied")))

    with pytest.raises(StartupRegistrationError, match="denied"):
        operation(registry)


class FakeStartupTaskApi:
    """StartupTask double whose request_enable follows the rules Windows applies."""

    def __init__(
        self,
        state: StartupTaskState = StartupTaskState.DISABLED,
        error: OSError | None = None,
        *,
        stays_off: bool = False,
    ) -> None:
        self.current = state
        self.error = error
        self.stays_off = stays_off
        self.calls: list[str] = []

    def state(self) -> StartupTaskState:
        self._fail_if_asked()
        return self.current

    def request_enable(self) -> StartupTaskState:
        self._fail_if_asked()
        self.calls.append("enable")
        # Windows never re-enables a task the user or a policy turned off.
        if self.current == StartupTaskState.DISABLED and not self.stays_off:
            self.current = StartupTaskState.ENABLED
        return self.current

    def disable(self) -> None:
        self._fail_if_asked()
        self.calls.append("disable")
        if self.current == StartupTaskState.ENABLED:
            self.current = StartupTaskState.DISABLED

    def _fail_if_asked(self) -> None:
        if self.error is not None:
            raise self.error


def test_the_packaged_registry_satisfies_the_startup_registry_port() -> None:
    assert isinstance(PackagedStartupRegistry(FakeStartupTaskApi()), StartupRegistry)


def test_the_task_id_matches_the_manifest_name() -> None:
    assert STARTUP_TASK_ID == "SahhStartup"


def test_the_task_state_values_are_those_of_windows() -> None:
    assert [int(state) for state in StartupTaskState] == [0, 1, 2, 3, 4]


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        (StartupTaskState.DISABLED, None),
        (StartupTaskState.DISABLED_BY_USER, None),
        (StartupTaskState.DISABLED_BY_POLICY, None),
        (StartupTaskState.ENABLED, STARTUP_TASK_ID),
        (StartupTaskState.ENABLED_BY_POLICY, STARTUP_TASK_ID),
    ],
)
def test_an_enabled_task_reads_as_its_id(state: StartupTaskState, expected: str | None) -> None:
    assert PackagedStartupRegistry(FakeStartupTaskApi(state)).command() == expected


def test_setting_the_command_enables_the_task() -> None:
    api = FakeStartupTaskApi()
    registry = PackagedStartupRegistry(api)

    registry.set_command(STARTUP_TASK_ID)

    assert api.current == StartupTaskState.ENABLED
    assert registry.command() == STARTUP_TASK_ID


def test_removing_disables_the_task() -> None:
    api = FakeStartupTaskApi(StartupTaskState.ENABLED)

    PackagedStartupRegistry(api).remove()

    assert api.current == StartupTaskState.DISABLED


def test_removing_a_disabled_task_changes_nothing() -> None:
    api = FakeStartupTaskApi(StartupTaskState.DISABLED_BY_USER)

    PackagedStartupRegistry(api).remove()

    assert api.calls == []
    assert api.current == StartupTaskState.DISABLED_BY_USER


@pytest.mark.parametrize(
    ("state", "place"),
    [
        (StartupTaskState.DISABLED_BY_USER, "Task Manager"),
        (StartupTaskState.DISABLED_BY_POLICY, "policy"),
    ],
)
def test_a_task_turned_off_outside_sahh_is_reported_not_overridden(
    state: StartupTaskState, place: str
) -> None:
    api = FakeStartupTaskApi(state)

    with pytest.raises(StartupBlockedError, match=place):
        PackagedStartupRegistry(api).set_command(STARTUP_TASK_ID)

    assert api.current == state


def test_a_task_windows_leaves_off_is_a_failure_not_a_success() -> None:
    api = FakeStartupTaskApi(stays_off=True)

    with pytest.raises(StartupRegistrationError, match="left the startup task off") as caught:
        PackagedStartupRegistry(api).set_command(STARTUP_TASK_ID)

    assert not isinstance(caught.value, StartupBlockedError)


def test_a_task_enabled_by_policy_cannot_be_removed() -> None:
    api = FakeStartupTaskApi(StartupTaskState.ENABLED_BY_POLICY)

    with pytest.raises(StartupBlockedError, match="policy"):
        PackagedStartupRegistry(api).remove()


def test_the_user_turning_the_task_off_keeps_sahh_from_turning_it_on() -> None:
    api = FakeStartupTaskApi(StartupTaskState.DISABLED_BY_USER)
    service = StartupService(PackagedStartupRegistry(api), STARTUP_TASK_ID)

    with pytest.raises(StartupBlockedError):
        service.apply(enabled=True)

    assert api.current == StartupTaskState.DISABLED_BY_USER


@pytest.mark.parametrize("operation", ["command", "set_command", "remove"])
def test_a_failed_winrt_call_raises_a_registration_error(operation: str) -> None:
    registry = PackagedStartupRegistry(FakeStartupTaskApi(error=OSError("element not found")))
    calls: dict[str, Callable[[], object]] = {
        "command": registry.command,
        "set_command": lambda: registry.set_command(STARTUP_TASK_ID),
        "remove": registry.remove,
    }

    with pytest.raises(StartupRegistrationError, match="element not found"):
        calls[operation]()


def test_a_packaged_run_starts_through_the_startup_task() -> None:
    run_key = FakeRunKeyApi()
    task = FakeStartupTaskApi()

    service = select_startup(
        packaged=True,
        run_key=run_key,
        startup_task=lambda: task,
        executable=r"C:\Program Files\WindowsApps\Shishtawy.Sahh\sahh-tray.exe",
        frozen=True,
    )
    service.apply(enabled=True)

    assert service.available
    assert task.current == StartupTaskState.ENABLED
    assert run_key.values == {}


def test_an_installed_run_starts_through_the_run_key() -> None:
    run_key = FakeRunKeyApi()
    built: list[str] = []

    def startup_task() -> FakeStartupTaskApi:
        built.append("task")
        return FakeStartupTaskApi()

    service = select_startup(
        packaged=False,
        run_key=run_key,
        startup_task=startup_task,
        executable=r"C:\Users\Ada\AppData\Local\Programs\Sahh\sahh-tray.exe",
        frozen=True,
    )
    service.apply(enabled=True)

    assert run_key.values == {RUN_VALUE_NAME: COMMAND}
    assert built == []


def test_a_source_run_registers_nothing() -> None:
    service = select_startup(
        packaged=False,
        run_key=FakeRunKeyApi(),
        startup_task=FakeStartupTaskApi,
        executable=r"C:\Python313\python.exe",
        frozen=False,
    )

    assert not service.available
