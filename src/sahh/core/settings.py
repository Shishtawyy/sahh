"""User-configurable desktop settings model."""

from dataclasses import dataclass

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey


@dataclass(frozen=True, slots=True)
class AppSettings:
    """User preferences persisted across tray sessions.

    Attributes:
        layout_swap_hotkey: Global shortcut that triggers wrong-layout conversion.
        switch_layout_after_conversion: Whether the foreground window switches to the target
            layout after a conversion, and back to the source layout after a revert.
    """

    layout_swap_hotkey: Hotkey = DEFAULT_LAYOUT_SWAP_HOTKEY
    switch_layout_after_conversion: bool = True
