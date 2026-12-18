"""TOML file persistence for desktop user settings."""

import logging
import math
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from sahh.core.detection import MAX_CONFIDENCE, MIN_CONFIDENCE
from sahh.core.hotkey import Hotkey
from sahh.core.policy import ClipboardMode
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.errors import InvalidHotkeyError

logger = logging.getLogger(__name__)

_Value = TypeVar("_Value")

SETTINGS_FILENAME = "settings.toml"
SCHEMA_VERSION = 1
SWITCH_LAYOUT_KEY = "switch_layout_after_conversion"
CLIPBOARD_MODE_KEY = "clipboard_mode"
ASK_THRESHOLD_KEY = "clipboard_ask_threshold"
AUTO_FIX_THRESHOLD_KEY = "clipboard_auto_fix_threshold"
CLIPBOARD_HOTKEY_KEY = "clipboard_repair_hotkey"
START_WITH_WINDOWS_KEY = "start_with_windows"
INPUT_BOX_HOTKEY_KEY = "input_box_hotkey"
INPUT_BOX_MODE_KEY = "input_box_mode"
# The layout switch, clipboard repair, startup and input box settings were added within schema 1;
# files written before them omit the keys and keep their defaults.
_ALLOWED_KEYS = frozenset(
    {
        "schema_version",
        "layout_swap_hotkey",
        SWITCH_LAYOUT_KEY,
        CLIPBOARD_MODE_KEY,
        ASK_THRESHOLD_KEY,
        AUTO_FIX_THRESHOLD_KEY,
        CLIPBOARD_HOTKEY_KEY,
        START_WITH_WINDOWS_KEY,
        INPUT_BOX_HOTKEY_KEY,
        INPUT_BOX_MODE_KEY,
    }
)


def _boolean(value: object) -> bool | None:
    return value if isinstance(value, bool) else None


def _clipboard_mode(value: object) -> ClipboardMode | None:
    if isinstance(value, str) and value in ClipboardMode.__members__.values():
        return ClipboardMode(value)
    return None


def _shaping_mode(value: object) -> ShapingMode | None:
    if isinstance(value, str) and value in ShapingMode.__members__.values():
        return ShapingMode(value)
    return None


def _threshold(value: object) -> float | None:
    # bool is an int subclass, and TOML writes true and false for it, never a number.
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    number = float(value)
    if math.isnan(number) or not MIN_CONFIDENCE <= number <= MAX_CONFIDENCE:
        return None
    return number


def _hotkey(value: object) -> Hotkey | None:
    if not isinstance(value, str):
        return None
    try:
        return Hotkey.parse(value)
    except InvalidHotkeyError:
        return None


class TomlSettingsStore:
    """``SettingsStore`` reading and writing a small TOML file on disk."""

    def __init__(self, path: Path) -> None:
        """Create a store backed by ``path``."""
        self._path = path

    @property
    def path(self) -> Path:
        """Path to the TOML settings file."""
        return self._path

    def load(self) -> AppSettings:
        """Load settings from disk, falling back to defaults on missing or invalid files."""
        if not self._path.is_file():
            # A missing file is the normal state until the user first changes a setting.
            logger.debug("settings file %s not found; using defaults", self._path)
            return AppSettings()
        try:
            raw = self._path.read_text(encoding="utf-8")
            data = tomllib.loads(raw)
        except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as error:
            logger.warning("invalid settings file %s (%s); using defaults", self._path, error)
            return AppSettings()
        return self._parse(data)

    def save(self, settings: AppSettings) -> None:
        """Atomically write ``settings`` to disk."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        content = (
            f"schema_version = {SCHEMA_VERSION}\n"
            f'layout_swap_hotkey = "{settings.layout_swap_hotkey}"\n'
            f"{SWITCH_LAYOUT_KEY} = {str(settings.switch_layout_after_conversion).lower()}\n"
            f'{CLIPBOARD_MODE_KEY} = "{settings.clipboard_mode.value}"\n'
            # repr gives the shortest text that reads back as the same float, and TOML accepts it.
            f"{ASK_THRESHOLD_KEY} = {settings.clipboard_ask_threshold!r}\n"
            f"{AUTO_FIX_THRESHOLD_KEY} = {settings.clipboard_auto_fix_threshold!r}\n"
            f'{CLIPBOARD_HOTKEY_KEY} = "{settings.clipboard_repair_hotkey}"\n'
            f"{START_WITH_WINDOWS_KEY} = {str(settings.start_with_windows).lower()}\n"
            f'{INPUT_BOX_HOTKEY_KEY} = "{settings.input_box_hotkey}"\n'
            f'{INPUT_BOX_MODE_KEY} = "{settings.input_box_mode.value}"\n'
        )
        temporary = self._path.with_name(f"{self._path.name}.tmp")
        temporary.write_text(content, encoding="utf-8")
        temporary.replace(self._path)

    def _parse(self, data: dict[str, object]) -> AppSettings:
        unknown = sorted(data.keys() - _ALLOWED_KEYS)
        if unknown:
            logger.warning(
                "settings file %s contains unknown keys %s; using defaults", self._path, unknown
            )
            return AppSettings()
        if data.get("schema_version") != SCHEMA_VERSION:
            logger.warning(
                "settings file %s has unsupported schema_version; using defaults", self._path
            )
            return AppSettings()
        raw_hotkey = data.get("layout_swap_hotkey")
        if not isinstance(raw_hotkey, str):
            logger.warning(
                "settings file %s lacks a string layout_swap_hotkey; using defaults", self._path
            )
            return AppSettings()
        try:
            hotkey = Hotkey.parse(raw_hotkey)
        except InvalidHotkeyError as error:
            logger.warning(
                "settings file %s has invalid hotkey %r (%s); using defaults",
                self._path,
                raw_hotkey,
                error,
            )
            return AppSettings()
        defaults = AppSettings()
        return AppSettings(
            layout_swap_hotkey=hotkey,
            switch_layout_after_conversion=self._optional(
                data, SWITCH_LAYOUT_KEY, defaults.switch_layout_after_conversion, _boolean
            ),
            clipboard_mode=self._optional(
                data, CLIPBOARD_MODE_KEY, defaults.clipboard_mode, _clipboard_mode
            ),
            clipboard_ask_threshold=self._optional(
                data, ASK_THRESHOLD_KEY, defaults.clipboard_ask_threshold, _threshold
            ),
            clipboard_auto_fix_threshold=self._optional(
                data, AUTO_FIX_THRESHOLD_KEY, defaults.clipboard_auto_fix_threshold, _threshold
            ),
            clipboard_repair_hotkey=self._optional(
                data, CLIPBOARD_HOTKEY_KEY, defaults.clipboard_repair_hotkey, _hotkey
            ),
            start_with_windows=self._optional(
                data, START_WITH_WINDOWS_KEY, defaults.start_with_windows, _boolean
            ),
            input_box_hotkey=self._optional(
                data, INPUT_BOX_HOTKEY_KEY, defaults.input_box_hotkey, _hotkey
            ),
            input_box_mode=self._optional(
                data, INPUT_BOX_MODE_KEY, defaults.input_box_mode, _shaping_mode
            ),
        )

    def _optional(
        self,
        data: dict[str, object],
        key: str,
        default: _Value,
        convert: Callable[[object], _Value | None],
    ) -> _Value:
        if key not in data:
            return default
        value = convert(data[key])
        if value is None:
            # Only this optional key is wrong; resetting the others as well would lose valid
            # choices the user made.
            logger.warning("settings file %s has an invalid %s; using its default", self._path, key)
            return default
        return value
