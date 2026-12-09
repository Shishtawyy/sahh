from collections.abc import Mapping
from dataclasses import dataclass, field

from sahh.adapters.windows.layout import WindowsLayoutProvider, hkl_to_klid
from sahh.core.ports import LayoutProvider


@dataclass
class FakeLayoutApi:
    handles: tuple[int, ...] = (0x04090409, 0x04010C01)
    active_handle: int = 0x04010C01
    variants: Mapping[int, str] = field(default_factory=lambda: {0x0028: "00010401"})

    def keyboard_layout_handles(self) -> tuple[int, ...]:
        return self.handles

    def foreground_layout_handle(self) -> int:
        return self.active_handle

    def variant_klids_by_layout_id(self) -> Mapping[int, str]:
        return self.variants


def test_satisfies_layout_provider_port() -> None:
    assert isinstance(WindowsLayoutProvider(FakeLayoutApi()), LayoutProvider)


def test_decodes_standard_regional_and_variant_hkls_and_deduplicates() -> None:
    api = FakeLayoutApi(
        handles=(0x04090409, 0x04090809, 0x04010C01, 0xF0280C01, 0xF9990409, 0),
        active_handle=0x04010C01,
    )
    provider = WindowsLayoutProvider(api)
    assert provider.installed_layout_ids() == (
        "00000409",
        "00000401",
        "00010401",
        "f9990409",
    )
    assert provider.active_layout_id() == "00000401"


def test_zero_active_handle_returns_none_and_zero_high_word_uses_low_word() -> None:
    provider = WindowsLayoutProvider(FakeLayoutApi(active_handle=0))
    assert provider.active_layout_id() is None
    assert hkl_to_klid(0x00000409, {}) == "00000409"
