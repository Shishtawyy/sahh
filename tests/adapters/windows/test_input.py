import pytest

from sahh.adapters.windows.input import (
    UNASSIGNED_KEY,
    VK_C,
    VK_CONTROL,
    VK_LCONTROL,
    VK_LEFT,
    VK_LMENU,
    VK_LSHIFT,
    VK_LWIN,
    VK_RIGHT,
    VK_RMENU,
    VK_SHIFT,
    VK_V,
    KeyEvent,
    WindowsInputInjector,
)
from sahh.core.caret import CaretDirection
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


@pytest.mark.parametrize("method", ["copy", "paste"])
def test_blocked_input_propagates_counts_and_elevated_hint_to_caller(method: str) -> None:
    injector = WindowsInputInjector(FakeInputApi(blocked=True))
    with pytest.raises(
        InputInjectionError,
        match=r"possibly by an elevated window.*inserted 0 of 4 events",
    ) as raised:
        getattr(injector, method)()
    assert raised.value.requested == 4
    assert raised.value.inserted == 0
    assert raised.value.error_code is None


@pytest.mark.parametrize("method", ["copy", "paste"])
def test_partial_insertion_and_error_code_propagate_to_caller(method: str) -> None:
    api = FakeInputApi(held={VK_LSHIFT}, max_inserted=2, error_code=5)
    injector = WindowsInputInjector(api)
    with pytest.raises(InputInjectionError, match=r"inserted 2 of 5 events.*5") as raised:
        getattr(injector, method)()
    assert raised.value.requested == 5
    assert raised.value.inserted == 2
    assert raised.value.error_code == 5
    assert len(api.sent) == 2


@pytest.mark.parametrize(
    ("direction", "arrow"), [(CaretDirection.LEFT, VK_LEFT), (CaretDirection.RIGHT, VK_RIGHT)]
)
def test_extending_the_selection_holds_shift_over_each_arrow_press(
    direction: CaretDirection, arrow: int
) -> None:
    api = FakeInputApi()
    WindowsInputInjector(api).extend_selection(direction, 3)
    assert api.sent == [
        KeyEvent(VK_SHIFT, key_up=False),
        *_press(arrow) * 3,
        KeyEvent(VK_SHIFT, key_up=True),
    ]


def test_extending_the_selection_releases_held_modifiers_first() -> None:
    api = FakeInputApi(held={VK_LCONTROL})
    WindowsInputInjector(api).extend_selection(CaretDirection.LEFT, 1)
    assert api.sent[0] == KeyEvent(VK_LCONTROL, key_up=True)
    assert api.sent[1:] == [
        KeyEvent(VK_SHIFT, key_up=False),
        *_press(VK_LEFT),
        KeyEvent(VK_SHIFT, key_up=True),
    ]


def test_extending_by_no_steps_sends_nothing() -> None:
    api = FakeInputApi(held={VK_LCONTROL})
    WindowsInputInjector(api).extend_selection(CaretDirection.RIGHT, 0)
    assert api.sent == []
