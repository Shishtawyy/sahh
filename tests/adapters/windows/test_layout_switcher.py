from collections.abc import Mapping
from dataclasses import dataclass, field

import pytest

from sahh.adapters.windows.layout import WindowsLayoutSwitcher
from sahh.core.ports import LayoutSwitcher

FOREGROUND_WINDOW = 0x2040


@dataclass
class FakeLayoutSwitchApi:
    handles: tuple[int, ...] = (0x04090409, 0x04010C01, 0xF0280C01)
    variants: Mapping[int, str] = field(default_factory=lambda: {0x0028: "00010401"})
    window: int = FOREGROUND_WINDOW
    accepts: bool = True
    posted: list[tuple[int, int]] = field(default_factory=list)

    def keyboard_layout_handles(self) -> tuple[int, ...]:
        return self.handles

    def foreground_layout_handle(self) -> int:
        return self.handles[0]

    def variant_klids_by_layout_id(self) -> Mapping[int, str]:
        return self.variants

    def foreground_window(self) -> int:
        return self.window

    def post_input_language_change_request(self, window: int, layout_handle: int) -> bool:
        self.posted.append((window, layout_handle))
        return self.accepts


def test_satisfies_the_layout_switcher_port() -> None:
    assert isinstance(WindowsLayoutSwitcher(FakeLayoutSwitchApi()), LayoutSwitcher)


def test_requests_the_installed_handle_of_the_layout_in_the_foreground_window() -> None:
    api = FakeLayoutSwitchApi()
    assert WindowsLayoutSwitcher(api).activate("00000401")
    assert api.posted == [(FOREGROUND_WINDOW, 0x04010C01)]


def test_matches_variant_layouts_and_ignores_letter_case() -> None:
    api = FakeLayoutSwitchApi()
    assert WindowsLayoutSwitcher(api).activate("00010401")
    assert api.posted == [(FOREGROUND_WINDOW, 0xF0280C01)]


def test_a_layout_that_is_not_installed_is_not_requested() -> None:
    api = FakeLayoutSwitchApi()
    assert not WindowsLayoutSwitcher(api).activate("0000040c")
    assert api.posted == []


def test_without_a_foreground_window_nothing_is_requested() -> None:
    api = FakeLayoutSwitchApi(window=0)
    assert not WindowsLayoutSwitcher(api).activate("00000401")
    assert api.posted == []


def test_a_rejected_request_is_reported() -> None:
    assert not WindowsLayoutSwitcher(FakeLayoutSwitchApi(accepts=False)).activate("00000409")


def test_a_layout_installed_under_two_languages_prefers_its_own_language() -> None:
    api = FakeLayoutSwitchApi(handles=(0x04090409, 0x04010C01, 0x04010401))
    assert WindowsLayoutSwitcher(api).activate("00000401")
    assert api.posted == [(FOREGROUND_WINDOW, 0x04010401)]


@pytest.mark.parametrize("invalid_id", ["", "us", "not-hex!"])
def test_malformed_or_short_layout_id_returns_false_without_raising(invalid_id: str) -> None:
    api = FakeLayoutSwitchApi()
    assert not WindowsLayoutSwitcher(api).activate(invalid_id)
    assert api.posted == []
