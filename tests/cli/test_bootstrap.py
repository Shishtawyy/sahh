import importlib.metadata
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from sahh.bootstrap import (
    DesktopHooks,
    Services,
    build_desktop_runtime,
    build_services,
    select_rtl_display_layout,
)
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.layout import KeyboardLayout
from sahh.core.pack_registry import DirectoryPackSource, LanguagePackRegistry
from sahh.core.ports import RepairNotice
from sahh.core.settings import AppSettings

PACK_TOML = """\
schema_version = 1
id = "zz"
script = "Arab"
capabilities = ["baked_repair"]

[names]
en = "Test"
"""


def test_services_discover_built_in_packs_and_fixers() -> None:
    services = build_services()
    assert services.packs.rejected == ()
    assert services.fixers.rejected == ()
    assert "baked_repair" in services.fixers.fixer_ids
    assert services.packs.get("ar").script.script_id == "Arab"


def test_pack_directories_add_packs_using_built_in_scripts(tmp_path: Path) -> None:
    (tmp_path / "languages" / "zz").mkdir(parents=True)
    (tmp_path / "languages" / "zz" / "pack.toml").write_text(PACK_TOML, encoding="utf-8")
    services = build_services([tmp_path])
    assert services.packs.get("zz").name_in("en") == "Test"


def test_distribution_installs_the_command_and_plugin_groups() -> None:
    installed = importlib.metadata.entry_points()
    assert installed.select(group="console_scripts", name="sahh")
    fixers = {entry_point.name for entry_point in installed.select(group="sahh.fixers")}
    assert {"baked_repair", "layout_swap", "preshape"} <= fixers
    assert installed.select(group="sahh.language_packs", name="builtin")


class _StubHooks:
    def notify(self, _title: str, _message: str) -> None:
        return None

    def choose_target(self, _candidates: Sequence[KeyboardLayout]) -> KeyboardLayout | None:
        return None

    def offer_fix(self, _notice: RepairNotice, _on_fix: Callable[[], None]) -> None:
        return None

    def offer_undo(self, _notice: RepairNotice, _on_undo: Callable[[], None]) -> None:
        return None

    def dismiss(self) -> None:
        return None

    def open(
        self,
        _on_submit: Callable[[str], None],
        _on_cancel: Callable[[], None],
    ) -> None:
        return None

    def close(self) -> None:
        return None


def test_select_rtl_display_layout_picks_arabic_layout() -> None:
    layout = select_rtl_display_layout(build_services())
    assert layout is not None
    assert layout.layout_id == "ar-101"


def test_build_desktop_runtime_starts_without_hotkey_on_non_windows(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    services = build_services()
    stubs = _StubHooks()
    hooks = DesktopHooks(
        settings_path=tmp_path / "settings.toml",
        notifier=stubs,
        target_picker=stubs,
        platform="linux",
    )
    with caplog.at_level(logging.INFO, logger="sahh.bootstrap"):
        runtime = build_desktop_runtime(services, hooks)
    try:
        assert runtime.hotkey_controller is None
        assert runtime.clipboard_repair is None
        assert runtime.clipboard_hotkey_controller is None
        assert runtime.input_box_service is None
        assert runtime.input_box_hotkey_controller is None
        assert runtime.dispatch_native_message is None
        assert runtime.undo_service is None
        assert len(runtime.history) == 0
        assert runtime.settings_store.load() == AppSettings()
        assert runtime.display_layout is not None
        assert runtime.display_layout.layout_id == "ar-101"
        assert any("linux" in record.message for record in caplog.records)
    finally:
        runtime.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only runtime wiring")
def test_build_desktop_runtime_wires_windows_adapters_on_win32(tmp_path: Path) -> None:
    services = build_services()
    stubs = _StubHooks()
    hooks = DesktopHooks(
        settings_path=tmp_path / "settings.toml",
        notifier=stubs,
        target_picker=stubs,
        repair_prompt=stubs,
        input_box=stubs,
        platform="win32",
    )
    runtime = build_desktop_runtime(services, hooks)
    try:
        assert runtime.hotkey_controller is not None
        assert runtime.clipboard_repair is not None
        assert runtime.clipboard_hotkey_controller is not None
        assert runtime.input_box_service is not None
        assert runtime.input_box_hotkey_controller is not None
        assert runtime.undo_service is not None
        assert len(runtime.history) == 0
        assert runtime.settings_store.load() == AppSettings()
        assert runtime.dispatch_native_message is not None
        assert not runtime.dispatch_native_message(0)
    finally:
        runtime.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only runtime wiring")
def test_without_a_repair_prompt_clipboard_repair_stays_off(tmp_path: Path) -> None:
    stubs = _StubHooks()
    hooks = DesktopHooks(
        settings_path=tmp_path / "settings.toml",
        notifier=stubs,
        target_picker=stubs,
        platform="win32",
    )
    runtime = build_desktop_runtime(build_services(), hooks)
    try:
        assert runtime.clipboard_repair is None
        assert runtime.clipboard_hotkey_controller is None
        assert runtime.input_box_service is None
        assert runtime.input_box_hotkey_controller is None
        assert runtime.hotkey_controller is not None
    finally:
        runtime.close()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows-only runtime wiring")
def test_without_a_preshape_capable_pack_input_box_stays_off(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    empty_packs = LanguagePackRegistry.load([DirectoryPackSource(tmp_path)])
    services = Services(empty_packs, FixerRegistry.from_entry_points())
    stubs = _StubHooks()
    hooks = DesktopHooks(
        settings_path=tmp_path / "settings.toml",
        notifier=stubs,
        target_picker=stubs,
        input_box=stubs,
        platform="win32",
    )
    with caplog.at_level(logging.WARNING, logger="sahh.bootstrap"):
        runtime = build_desktop_runtime(services, hooks)
    try:
        assert runtime.input_box_service is None
        assert runtime.input_box_hotkey_controller is None
        assert any("pre-shaping input box is off" in record.message for record in caplog.records)
    finally:
        runtime.close()
