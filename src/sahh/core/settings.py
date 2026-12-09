"""User-configurable desktop settings model."""

from dataclasses import dataclass

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey


@dataclass(frozen=True, slots=True)
class AppSettings:
    """User preferences persisted across tray sessions.

    Attributes:
        layout_swap_hotkey: Global shortcut that triggers wrong-layout conversion.
    """

    layout_swap_hotkey: Hotkey = DEFAULT_LAYOUT_SWAP_HOTKEY
