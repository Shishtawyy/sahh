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


def test_missing_settings_file_falls_back_to_default_without_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = TomlSettingsStore(tmp_path / "missing.toml")
    with caplog.at_level(logging.DEBUG):
        loaded = store.load()
    assert loaded == AppSettings(layout_swap_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY)
    assert caplog.records
    assert all(record.levelno < logging.WARNING for record in caplog.records)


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


def test_layout_switch_after_conversion_is_on_by_default() -> None:
    assert AppSettings().switch_layout_after_conversion


def test_saves_and_reloads_the_layout_switch_setting(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    store = TomlSettingsStore(path)
    settings = AppSettings(switch_layout_after_conversion=False)

    store.save(settings)

    assert "switch_layout_after_conversion = false" in path.read_text(encoding="utf-8")
    assert store.load() == settings


def test_a_file_without_the_layout_switch_setting_keeps_its_default(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text("schema_version = 1\nlayout_swap_hotkey = 'Ctrl+L'\n", encoding="utf-8")

    loaded = TomlSettingsStore(path).load()

    assert loaded == AppSettings(layout_swap_hotkey=Hotkey.parse("Ctrl+L"))
    assert loaded.switch_layout_after_conversion


def test_a_non_boolean_layout_switch_setting_keeps_the_hotkey_and_the_default_switch(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        "schema_version = 1\nlayout_swap_hotkey = 'Ctrl+L'\n"
        "switch_layout_after_conversion = 'yes'\n",
        encoding="utf-8",
    )
    with caplog.at_level(logging.WARNING):
        loaded = TomlSettingsStore(path).load()
    assert loaded == AppSettings(layout_swap_hotkey=Hotkey.parse("Ctrl+L"))
    assert "switch_layout_after_conversion" in caplog.text
