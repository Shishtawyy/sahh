from collections.abc import Callable

import pytest

from sahh.adapters.windows.startup import RUN_VALUE_NAME, WindowsStartupRegistry
from sahh.core.ports import StartupRegistry
from sahh.errors import StartupRegistrationError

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
