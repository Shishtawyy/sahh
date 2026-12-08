import pytest

from sahh.adapters.windows.input import (
    UNASSIGNED_KEY,
    VK_C,
    VK_CONTROL,
    VK_LCONTROL,
    VK_LMENU,
    VK_LSHIFT,
    VK_LWIN,
    VK_RMENU,
    VK_V,
    KeyEvent,
    WindowsInputInjector,
)
from sahh.core.ports import InputInjector
from sahh.errors import InputInjectionError
from tests.adapters.windows.fakes import FakeInputApi


def _press(virtual_key: int) -> list[KeyEvent]:
    return [KeyEvent(virtual_key, key_up=False), KeyEvent(virtual_key, key_up=True)]


def _chord(virtual_key: int) -> list[KeyEvent]:
    return [
        KeyEvent(VK_CONTROL, key_up=False),
        *_press(virtual_key),
        KeyEvent(VK_CONTROL, key_up=True),
    ]


def test_satisfies_the_input_port() -> None:
    assert isinstance(WindowsInputInjector(FakeInputApi()), InputInjector)


def test_paste_sends_ctrl_v() -> None:
    api = FakeInputApi()
    WindowsInputInjector(api).paste()
    assert api.sent == _chord(VK_V)


def test_copy_sends_ctrl_c() -> None:
    api = FakeInputApi()
    WindowsInputInjector(api).copy()
    assert api.sent == _chord(VK_C)


def test_releases_held_modifiers_first() -> None:
    api = FakeInputApi(held={VK_LCONTROL, VK_LSHIFT})
    WindowsInputInjector(api).paste()
    assert api.sent == [
        KeyEvent(VK_LSHIFT, key_up=True),
        KeyEvent(VK_LCONTROL, key_up=True),
        *_chord(VK_V),
    ]


@pytest.mark.parametrize("held", [VK_LMENU, VK_RMENU, VK_LWIN])
def test_masks_alt_and_win_releases_so_no_menu_opens(held: int) -> None:
    api = FakeInputApi(held={held})
    WindowsInputInjector(api).paste()
    assert api.sent == [*_press(UNASSIGNED_KEY), KeyEvent(held, key_up=True), *_chord(VK_V)]


def test_blocked_input_is_reported() -> None:
    with pytest.raises(InputInjectionError, match="blocked"):
        WindowsInputInjector(FakeInputApi(blocked=True)).paste()
