import pytest

from sahh.adapters.windows.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    MOD_WIN,
    WindowsHotkeyBackend,
)
from sahh.core.hotkey import Hotkey
from sahh.core.ports import HotkeyBackend
from sahh.errors import HotkeyRegistrationError
from tests.adapters.windows.fakes import FakeHotkeyApi


class Calls:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> None:
        self.count += 1


def test_satisfies_the_hotkey_port() -> None:
    assert isinstance(WindowsHotkeyBackend(FakeHotkeyApi()), HotkeyBackend)


@pytest.mark.parametrize(
    ("text", "modifiers", "virtual_key"),
    [
        ("Ctrl+Alt+L", MOD_CONTROL | MOD_ALT, 0x4C),
        ("Shift+Win+1", MOD_SHIFT | MOD_WIN, 0x31),
        ("Ctrl+F12", MOD_CONTROL, 0x7B),
        ("Alt+F24", MOD_ALT, 0x87),
        ("Ctrl+Backquote", MOD_CONTROL, 0xC0),
    ],
)
def test_registers_with_win32_codes_and_without_auto_repeat(
    text: str, modifiers: int, virtual_key: int
) -> None:
    api = FakeHotkeyApi()
    WindowsHotkeyBackend(api).register(Hotkey.parse(text), Calls())
    assert list(api.registered.values()) == [(modifiers | MOD_NOREPEAT, virtual_key)]


def test_dispatches_a_hotkey_message_to_its_callback() -> None:
    api = FakeHotkeyApi()
    backend = WindowsHotkeyBackend(api)
    first, second = Calls(), Calls()
    backend.register(Hotkey.parse("Ctrl+Alt+L"), first)
    backend.register(Hotkey.parse("Ctrl+Alt+P"), second)
    (first_id, second_id) = api.registered
    backend.dispatch(second_id)
    assert (first.count, second.count) == (0, 1)
    backend.dispatch(first_id + second_id + 100)
    assert (first.count, second.count) == (0, 1)


def test_a_hotkey_taken_by_another_application_is_reported() -> None:
    api = FakeHotkeyApi(taken={(MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, 0x4C)})
    backend = WindowsHotkeyBackend(api)
    with pytest.raises(HotkeyRegistrationError, match="Ctrl\\+Alt\\+L is in use"):
        backend.register(Hotkey.parse("Ctrl+Alt+L"), Calls())
    backend.unregister(Hotkey.parse("Ctrl+Alt+L"))
    assert api.registered == {}


def test_a_hotkey_cannot_be_registered_twice() -> None:
    backend = WindowsHotkeyBackend(FakeHotkeyApi())
    backend.register(Hotkey.parse("Ctrl+Alt+L"), Calls())
    with pytest.raises(HotkeyRegistrationError, match="already registered"):
        backend.register(Hotkey.parse("ctrl+alt+l"), Calls())


def test_unregistering_releases_the_hotkey() -> None:
    api = FakeHotkeyApi()
    backend = WindowsHotkeyBackend(api)
    callback = Calls()
    backend.register(Hotkey.parse("Ctrl+Alt+L"), callback)
    (hotkey_id,) = api.registered
    backend.unregister(Hotkey.parse("Ctrl+Alt+L"))
    assert api.registered == {}
    backend.dispatch(hotkey_id)
    assert callback.count == 0
    backend.register(Hotkey.parse("Ctrl+Alt+L"), callback)
    assert list(api.registered) != [hotkey_id]
