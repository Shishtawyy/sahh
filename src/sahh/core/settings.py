"""User-configurable desktop settings model."""

from dataclasses import dataclass

from sahh.core.detection import validate_unit_interval
from sahh.core.hotkey import (
    DEFAULT_CLIPBOARD_REPAIR_HOTKEY,
    DEFAULT_INPUT_BOX_HOTKEY,
    DEFAULT_LAYOUT_SWAP_HOTKEY,
    Hotkey,
)
from sahh.core.policy import (
    DEFAULT_AUTO_FIX_THRESHOLD,
    DEFAULT_CONFIDENCE_THRESHOLD,
    ClipboardMode,
    ConfidencePolicy,
)
from sahh.core.shaping import ShapingMode


@dataclass(frozen=True, slots=True)
class AppSettings:
    """User preferences persisted across tray sessions.

    Attributes:
        layout_swap_hotkey: Global shortcut that triggers wrong-layout conversion.
        switch_layout_after_conversion: Whether the foreground window switches to the target
            layout after a conversion, and back to the source layout after a revert.
        clipboard_mode: How copied text with a detected defect is handled (design 2.2).
        clipboard_ask_threshold: Lowest confidence at which Ask first offers a fix.
        clipboard_auto_fix_threshold: Lowest confidence at which Auto-fix applies a fix.
        clipboard_repair_hotkey: Global shortcut that repairs the clipboard in any mode.
        start_with_windows: Whether the tray application starts when the user signs in.
        input_box_hotkey: Global shortcut that opens the pre-shaping input box.
        input_box_mode: Output ordering produced by the pre-shaping input box.

    Raises:
        InvalidConfidenceError: If a threshold is outside ``[0, 1]``.
    """

    layout_swap_hotkey: Hotkey = DEFAULT_LAYOUT_SWAP_HOTKEY
    switch_layout_after_conversion: bool = True
    clipboard_mode: ClipboardMode = ClipboardMode.ASK_FIRST
    clipboard_ask_threshold: float = DEFAULT_CONFIDENCE_THRESHOLD
    clipboard_auto_fix_threshold: float = DEFAULT_AUTO_FIX_THRESHOLD
    clipboard_repair_hotkey: Hotkey = DEFAULT_CLIPBOARD_REPAIR_HOTKEY
    start_with_windows: bool = True
    input_box_hotkey: Hotkey = DEFAULT_INPUT_BOX_HOTKEY
    input_box_mode: ShapingMode = ShapingMode.SHAPE_AND_REVERSE

    def __post_init__(self) -> None:
        validate_unit_interval(self.clipboard_ask_threshold, "clipboard_ask_threshold")
        validate_unit_interval(self.clipboard_auto_fix_threshold, "clipboard_auto_fix_threshold")

    def confidence_policy(self) -> ConfidencePolicy:
        """Return the clipboard policy these settings describe."""
        return ConfidencePolicy(
            self.clipboard_mode, self.clipboard_ask_threshold, self.clipboard_auto_fix_threshold
        )
