"""TOML file persistence for desktop user settings."""

import logging
import tomllib
from pathlib import Path

from sahh.core.hotkey import Hotkey
from sahh.core.settings import AppSettings
from sahh.errors import InvalidHotkeyError

logger = logging.getLogger(__name__)

SETTINGS_FILENAME = "settings.toml"
SCHEMA_VERSION = 1
SWITCH_LAYOUT_KEY = "switch_layout_after_conversion"
# The layout switch setting was added within schema 1; files written before it omit the key and
# keep its default.
_ALLOWED_KEYS = frozenset({"schema_version", "layout_swap_hotkey", SWITCH_LAYOUT_KEY})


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
        default_switch = AppSettings().switch_layout_after_conversion
        switch_layout = data.get(SWITCH_LAYOUT_KEY, default_switch)
        if not isinstance(switch_layout, bool):
            # Only this optional key is wrong; resetting the hotkey as well would lose a valid
            # choice the user made.
            logger.warning(
                "settings file %s has a non-boolean %s; using its default",
                self._path,
                SWITCH_LAYOUT_KEY,
            )
            switch_layout = default_switch
        return AppSettings(layout_swap_hotkey=hotkey, switch_layout_after_conversion=switch_layout)
