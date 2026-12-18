import logging
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.adapters.settings import TomlSettingsStore
from sahh.core.hotkey import (
    DEFAULT_CLIPBOARD_REPAIR_HOTKEY,
    DEFAULT_INPUT_BOX_HOTKEY,
    DEFAULT_LAYOUT_SWAP_HOTKEY,
    VALID_KEYS,
    Hotkey,
    Modifier,
)
from sahh.core.policy import ClipboardMode, ConfidencePolicy
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.errors import InvalidConfidenceError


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


def test_clipboard_repair_defaults_follow_the_design() -> None:
    settings = AppSettings()
    assert settings.clipboard_mode is ClipboardMode.ASK_FIRST
    assert settings.clipboard_ask_threshold == pytest.approx(0.60)
    assert settings.clipboard_auto_fix_threshold == pytest.approx(0.85)
    assert settings.clipboard_repair_hotkey == DEFAULT_CLIPBOARD_REPAIR_HOTKEY
    assert str(DEFAULT_CLIPBOARD_REPAIR_HOTKEY) == "Ctrl+Alt+Backquote"
    assert settings.confidence_policy() == ConfidencePolicy(ClipboardMode.ASK_FIRST, 0.60, 0.85)


@pytest.mark.parametrize("threshold", [-0.1, 1.5, float("nan")])
def test_settings_refuse_a_threshold_outside_the_unit_interval(threshold: float) -> None:
    with pytest.raises(InvalidConfidenceError):
        AppSettings(clipboard_ask_threshold=threshold)
    with pytest.raises(InvalidConfidenceError):
        AppSettings(clipboard_auto_fix_threshold=threshold)


def test_a_file_without_the_clipboard_repair_settings_keeps_their_defaults(
    tmp_path: Path,
) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        "schema_version = 1\nlayout_swap_hotkey = 'Ctrl+Alt+K'\n"
        "switch_layout_after_conversion = false\n",
        encoding="utf-8",
    )
    assert TomlSettingsStore(path).load() == AppSettings(
        layout_swap_hotkey=Hotkey(Modifier.CTRL | Modifier.ALT, "K"),
        switch_layout_after_conversion=False,
    )


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("clipboard_mode = 'sometimes'", "clipboard_mode"),
        ("clipboard_mode = 3", "clipboard_mode"),
        ("clipboard_ask_threshold = 1.5", "clipboard_ask_threshold"),
        ("clipboard_ask_threshold = 'high'", "clipboard_ask_threshold"),
        ("clipboard_ask_threshold = true", "clipboard_ask_threshold"),
        ("clipboard_auto_fix_threshold = -0.2", "clipboard_auto_fix_threshold"),
        ("clipboard_auto_fix_threshold = nan", "clipboard_auto_fix_threshold"),
        ("clipboard_repair_hotkey = 'Hyper+V'", "clipboard_repair_hotkey"),
        ("clipboard_repair_hotkey = 7", "clipboard_repair_hotkey"),
        ("start_with_windows = 'yes'", "start_with_windows"),
        ("start_with_windows = 1", "start_with_windows"),
    ],
)
def test_an_invalid_clipboard_setting_falls_back_to_its_own_default_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, line: str, key: str
) -> None:
    valid_lines = [
        "schema_version = 1",
        "layout_swap_hotkey = 'Ctrl+Alt+K'",
        "clipboard_mode = 'auto_fix'",
        "clipboard_ask_threshold = 0.5",
        "clipboard_auto_fix_threshold = 0.9",
        "clipboard_repair_hotkey = 'Ctrl+Shift+F9'",
        "start_with_windows = false",
    ]
    lines = [entry for entry in valid_lines if not entry.startswith(f"{key} = ")] + [line]
    path = tmp_path / "settings.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        loaded = TomlSettingsStore(path).load()

    expected = AppSettings(
        layout_swap_hotkey=Hotkey(Modifier.CTRL | Modifier.ALT, "K"),
        clipboard_mode=ClipboardMode.AUTO_FIX,
        clipboard_ask_threshold=0.5,
        clipboard_auto_fix_threshold=0.9,
        clipboard_repair_hotkey=Hotkey(Modifier.CTRL | Modifier.SHIFT, "F9"),
        start_with_windows=False,
    )
    assert loaded == replace(expected, **{key: getattr(AppSettings(), key)})
    assert key in caplog.text


def test_start_with_windows_is_on_by_default() -> None:
    assert AppSettings().start_with_windows is True


def test_a_file_without_the_startup_setting_keeps_its_default(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text("schema_version = 1\nlayout_swap_hotkey = 'Ctrl+Backquote'\n", encoding="utf-8")

    assert TomlSettingsStore(path).load().start_with_windows is True


def test_an_integer_threshold_is_read_as_a_number(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        "schema_version = 1\nlayout_swap_hotkey = 'Ctrl+Backquote'\n"
        "clipboard_auto_fix_threshold = 1\n",
        encoding="utf-8",
    )
    assert TomlSettingsStore(path).load().clipboard_auto_fix_threshold == 1.0


def test_input_box_defaults_follow_the_design() -> None:
    settings = AppSettings()
    assert settings.input_box_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert str(DEFAULT_INPUT_BOX_HOTKEY) == "Ctrl+Shift+Backquote"
    assert settings.input_box_mode is ShapingMode.SHAPE_AND_REVERSE


def test_a_file_without_the_input_box_settings_keeps_their_defaults(tmp_path: Path) -> None:
    path = tmp_path / "settings.toml"
    path.write_text(
        "schema_version = 1\nlayout_swap_hotkey = 'Ctrl+Alt+K'\nclipboard_mode = 'off'\n",
        encoding="utf-8",
    )
    assert TomlSettingsStore(path).load() == AppSettings(
        layout_swap_hotkey=Hotkey(Modifier.CTRL | Modifier.ALT, "K"),
        clipboard_mode=ClipboardMode.OFF,
    )


@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("input_box_hotkey = 'Hyper+I'", "input_box_hotkey"),
        ("input_box_hotkey = 9", "input_box_hotkey"),
        ("input_box_mode = 'reverse_only'", "input_box_mode"),
        ("input_box_mode = 4", "input_box_mode"),
    ],
)
def test_an_invalid_input_box_setting_falls_back_to_its_own_default_alone(
    tmp_path: Path, caplog: pytest.LogCaptureFixture, line: str, key: str
) -> None:
    valid_lines = [
        "schema_version = 1",
        "layout_swap_hotkey = 'Ctrl+Alt+K'",
        "input_box_hotkey = 'Ctrl+Alt+I'",
        "input_box_mode = 'shape_only'",
    ]
    lines = [entry for entry in valid_lines if not entry.startswith(f"{key} = ")] + [line]
    path = tmp_path / "settings.toml"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    with caplog.at_level(logging.WARNING):
        loaded = TomlSettingsStore(path).load()

    expected = AppSettings(
        layout_swap_hotkey=Hotkey(Modifier.CTRL | Modifier.ALT, "K"),
        input_box_hotkey=Hotkey(Modifier.CTRL | Modifier.ALT, "I"),
        input_box_mode=ShapingMode.SHAPE_ONLY,
    )
    assert loaded == replace(expected, **{key: getattr(AppSettings(), key)})
    assert key in caplog.text


HOTKEYS = st.builds(
    Hotkey,
    st.sampled_from(
        [Modifier.CTRL, Modifier.CTRL | Modifier.ALT, Modifier.CTRL | Modifier.SHIFT, Modifier.WIN]
    ),
    st.sampled_from(sorted(VALID_KEYS)),
)
UNIT = st.floats(min_value=0.0, max_value=1.0, allow_nan=False)


@given(
    settings=st.builds(
        AppSettings,
        layout_swap_hotkey=HOTKEYS,
        switch_layout_after_conversion=st.booleans(),
        clipboard_mode=st.sampled_from(ClipboardMode),
        clipboard_ask_threshold=UNIT,
        clipboard_auto_fix_threshold=UNIT,
        clipboard_repair_hotkey=HOTKEYS,
        start_with_windows=st.booleans(),
        input_box_hotkey=HOTKEYS,
        input_box_mode=st.sampled_from(ShapingMode),
    )
)
def test_every_setting_survives_a_save_and_a_load(settings: AppSettings) -> None:
    with tempfile.TemporaryDirectory() as directory:
        store = TomlSettingsStore(Path(directory) / "settings.toml")
        store.save(settings)
        assert store.load() == settings
