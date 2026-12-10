from sahh.adapters.windows.hotkey import VK_OEM_3
from sahh.adapters.windows.input import (
    VK_CONTROL,
    VK_LMENU,
    VK_LWIN,
    VK_MENU,
    VK_RCONTROL,
    VK_RSHIFT,
    VK_RWIN,
    VK_SHIFT,
    WindowsKeyStateReader,
)
from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey
from sahh.core.ports import KeyStateReader
from tests.adapters.windows.fakes import FakeInputApi


def test_satisfies_the_key_state_port() -> None:
    assert isinstance(WindowsKeyStateReader(FakeInputApi()), KeyStateReader)


def test_reports_no_keys_once_everything_is_released() -> None:
    reader = WindowsKeyStateReader(FakeInputApi())
    assert reader.held_keys(DEFAULT_LAYOUT_SWAP_HOTKEY) == ()


def test_names_the_modifiers_and_key_still_held() -> None:
    reader = WindowsKeyStateReader(FakeInputApi(held={VK_CONTROL, VK_OEM_3}))
    assert reader.held_keys(DEFAULT_LAYOUT_SWAP_HOTKEY) == ("Ctrl", "Backquote")


def test_reads_only_the_keys_of_the_hotkey() -> None:
    reader = WindowsKeyStateReader(FakeInputApi(held={VK_SHIFT, VK_MENU}))
    assert reader.held_keys(Hotkey.parse("Ctrl+Alt+F5")) == ("Alt",)


def test_win_counts_as_held_on_either_side() -> None:
    hotkey = Hotkey.parse("Win+Shift+A")
    assert WindowsKeyStateReader(FakeInputApi(held={VK_RWIN})).held_keys(hotkey) == ("Win",)
    assert WindowsKeyStateReader(FakeInputApi(held={VK_LWIN, ord("A")})).held_keys(hotkey) == (
        "Win",
        "A",
    )


def test_sided_ctrl_alt_and_shift_virtual_keys_count_as_held() -> None:
    hotkey = Hotkey.parse("Ctrl+Alt+Shift+Backquote")
    reader = WindowsKeyStateReader(FakeInputApi(held={VK_RCONTROL, VK_LMENU, VK_RSHIFT}))
    assert reader.held_keys(hotkey) == ("Ctrl", "Alt", "Shift")
