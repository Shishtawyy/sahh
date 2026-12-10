"""Installed and foreground keyboard layouts via Win32 HKL handles."""

from collections.abc import Mapping
from typing import Protocol

WORD_MASK = 0xFFFF
DWORD_MASK = 0xFFFFFFFF
WORD_SHIFT = 16
VARIANT_FLAG_MASK = 0xF000
VARIANT_FLAG_VALUE = 0xF000
VARIANT_ID_MASK = 0x0FFF
KLID_LENGTH = 8
KLID_LANGUAGE_DIGITS = 4
HEXADECIMAL = 16
HEX_DIGITS = frozenset("0123456789abcdef")


class LayoutApi(Protocol):
    """Win32 and registry queries needed to resolve installed keyboard layouts."""

    def keyboard_layout_handles(self) -> tuple[int, ...]:
        """GetKeyboardLayoutList; return installed HKL handles."""
        ...

    def foreground_layout_handle(self) -> int:
        """GetKeyboardLayout for the foreground window's thread."""
        ...

    def variant_klids_by_layout_id(self) -> Mapping[int, str]:
        """Map 12-bit ``Layout Id`` values from the registry to 8-hex-digit KLIDs."""
        ...


def hkl_to_klid(handle: int, variant_klids: Mapping[int, str]) -> str | None:
    """Convert a Win32 ``HKL`` handle to an 8-hex-digit lowercase KLID, or ``None`` if zero."""
    unsigned = handle & DWORD_MASK
    if unsigned == 0:
        return None
    high_word = (unsigned >> WORD_SHIFT) & WORD_MASK
    low_word = unsigned & WORD_MASK
    # Variant layouts (such as Arabic 102 or Dvorak) store 0xF000 | LayoutId in the high word;
    # standard layouts store the physical layout LANGID directly in the high word.
    if (high_word & VARIANT_FLAG_MASK) == VARIANT_FLAG_VALUE:
        layout_number = high_word & VARIANT_ID_MASK
        mapped = variant_klids.get(layout_number)
        if mapped is not None:
            return mapped.lower()
        return f"f{layout_number:03x}{low_word:04x}"
    device = high_word if high_word != 0 else low_word
    return f"{device:08x}"


class LayoutSwitchApi(LayoutApi, Protocol):
    """Win32 calls needed to change the keyboard layout of the foreground window."""

    def foreground_window(self) -> int:
        """GetForegroundWindow; return 0 when no window holds foreground focus."""
        ...

    def post_input_language_change_request(self, window: int, layout_handle: int) -> bool:
        """PostMessage ``WM_INPUTLANGCHANGEREQUEST`` with ``layout_handle`` to ``window``."""
        ...


class WindowsLayoutProvider:
    """``LayoutProvider`` over Win32 ``GetKeyboardLayoutList`` and ``GetKeyboardLayout``."""

    def __init__(self, api: LayoutApi) -> None:
        """Create a provider backed by ``api``."""
        self._api = api
        self._variants: Mapping[int, str] | None = None

    def installed_layout_ids(self) -> tuple[str, ...]:
        """Return unique installed KLIDs in the order reported by Windows."""
        variants = self._variant_map()
        seen: list[str] = []
        for handle in self._api.keyboard_layout_handles():
            klid = hkl_to_klid(handle, variants)
            if klid is not None and klid not in seen:
                seen.append(klid)
        return tuple(seen)

    def active_layout_id(self) -> str | None:
        """Return the KLID active in the foreground window, or ``None`` if unknown."""
        return hkl_to_klid(self._api.foreground_layout_handle(), self._variant_map())

    def _variant_map(self) -> Mapping[int, str]:
        if self._variants is None:
            self._variants = self._api.variant_klids_by_layout_id()
        return self._variants


class WindowsLayoutSwitcher:
    """``LayoutSwitcher`` posting ``WM_INPUTLANGCHANGEREQUEST`` to the foreground window.

    The request names an installed ``HKL``, so only layouts in the user's language list can be
    activated; the window's thread may still refuse it.
    """

    def __init__(self, api: LayoutSwitchApi) -> None:
        """Create a switcher backed by ``api``."""
        self._api = api

    def activate(self, system_layout_id: str) -> bool:
        """Request the installed layout ``system_layout_id`` in the foreground window."""
        handle = self._installed_handle(system_layout_id.lower())
        window = self._api.foreground_window()
        if handle is None or window == 0:
            return False
        return self._api.post_input_language_change_request(window, handle)

    def _installed_handle(self, klid: str) -> int | None:
        if len(klid) != KLID_LENGTH or any(char not in HEX_DIGITS for char in klid):
            return None
        variants = self._api.variant_klids_by_layout_id()
        matches = [
            handle
            for handle in self._api.keyboard_layout_handles()
            if hkl_to_klid(handle, variants) == klid
        ]
        if not matches:
            return None
        # A layout added under several languages has one handle per language; the one whose
        # language word matches the KLID's own language is the user's usual choice.
        language = int(klid[-KLID_LANGUAGE_DIGITS:], HEXADECIMAL)
        own_language = [handle for handle in matches if handle & WORD_MASK == language]
        return next(iter(own_language or matches), None)
