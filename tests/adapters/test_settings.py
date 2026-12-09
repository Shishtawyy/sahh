import logging
from pathlib import Path

import pytest

from sahh.adapters.settings import TomlSettingsStore
from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.settings import AppSettings


def test_saves_and_reloads_configured_hotkey(tmp_path: Path) -> None:
    path = tmp_path / "config" / "settings.toml"
    store = TomlSettingsStore(path)
    custom = Hotkey(Modifier.CTRL | Modifier.SHIFT, "L")

    store.save(AppSettings(layout_swap_hotkey=custom))

    assert path.is_file()
    assert store.load() == AppSettings(layout_swap_hotkey=custom)


def test_missing_settings_file_falls_back_to_default_and_logs_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = TomlSettingsStore(tmp_path / "missing.toml")
    with caplog.at_level(logging.WARNING):
        loaded = store.load()
    assert loaded == AppSettings(layout_swap_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY)
    assert any(record.levelno == logging.WARNING for record in caplog.records)


@pytest.mark.parametrize(
    "content",
    [
        "not = [valid toml",
        "schema_version = 2\nlayout_swap_hotkey = 'Ctrl+L'\n",
        "schema_version = 1\nlayout_swap_hotkey = 42\n",
        "schema_version = 1\nlayout_swap_hotkey = 'NotAModifier+L'\n",
        "schema_version = 1\nunknown_key = true\n",
    ],
)
def test_invalid_settings_file_falls_back_to_default_and_logs_warning(
    tmp_path: Path, content: str, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(content, encoding="utf-8")
    store = TomlSettingsStore(path)

    with caplog.at_level(logging.WARNING):
        loaded = store.load()

    assert loaded == AppSettings(layout_swap_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY)
    assert any(record.levelno == logging.WARNING for record in caplog.records)
