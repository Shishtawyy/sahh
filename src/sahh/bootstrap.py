"""Composition root: discovers language packs, fixer plugins and desktop adapters."""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from sahh.core.fixer import Fixer
    from sahh.core.language_pack import LanguagePack
    from sahh.core.layout import KeyboardLayout
    from sahh.core.ports import Notifier, SettingsStore, TargetLayoutPicker

from sahh.adapters.settings import TomlSettingsStore
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.history import FixHistory
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.layout_fix import LayoutFixDependencies, LayoutFixService
from sahh.core.pack_registry import (
    DirectoryPackSource,
    LanguagePackRegistry,
    PackSource,
    entry_point_pack_sources,
)
from sahh.core.script import TextDirection
from sahh.core.undo import UndoService
from sahh.errors import PackSelectionError
from sahh.fixers.layout_swap import LayoutConversion

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Services:
    """Registries shared by the user interfaces."""

    packs: LanguagePackRegistry
    fixers: FixerRegistry

    def create_fixer(self, fixer_id: str, pack_id: str | None = None) -> Fixer:
        """Create a fixer for the named pack, or for the only pack that supports it.

        Args:
            fixer_id: Identifier of the fixer plugin.
            pack_id: Identifier of the language pack, or None to pick the only compatible one.

        Returns:
            The configured fixer.

        Raises:
            PackNotFoundError: If ``pack_id`` names no loaded pack.
            PackSelectionError: If ``pack_id`` is None and not exactly one pack is compatible.
            FixerNotFoundError: If no fixer has identifier ``fixer_id``.
            CapabilityMismatchError: If the pack lacks the data the fixer needs.
        """
        pack = self.packs.get(pack_id) if pack_id is not None else self._only_pack_for(fixer_id)
        return self.fixers.create(fixer_id, pack)

    def _only_pack_for(self, fixer_id: str) -> LanguagePack:
        compatible = [
            pack for pack in self.packs.packs if fixer_id in self.fixers.compatible_fixer_ids(pack)
        ]
        if len(compatible) != 1:
            names = ", ".join(pack.pack_id for pack in compatible) or "none"
            message = f"choose a language pack for {fixer_id!r}; compatible packs: {names}"
            raise PackSelectionError(message)
        return compatible[0]


@dataclass(frozen=True, slots=True)
class DesktopHooks:
    """UI ports and configuration path supplied by ``sahh.ui`` to the composition root."""

    settings_path: Path
    notifier: Notifier
    target_picker: TargetLayoutPicker
    platform: str = sys.platform


@dataclass(frozen=True, slots=True)
class DesktopRuntime:
    """Wired desktop services, hotkey controller, message dispatcher and teardown hook."""

    settings_store: SettingsStore
    history: FixHistory
    undo_service: UndoService | None
    hotkey_controller: LayoutHotkeyController | None
    display_layout: KeyboardLayout | None
    dispatch_native_message: Callable[[int], bool] | None
    close: Callable[[], None]


def build_services(pack_directories: Sequence[Path] = ()) -> Services:
    """Discover installed packs and fixers, with ``pack_directories`` taking precedence.

    Invalid packs and plugins are skipped and listed in the registries' ``rejected``.
    """
    sources: list[PackSource] = [
        *entry_point_pack_sources(),
        *(DirectoryPackSource(directory) for directory in pack_directories),
    ]
    return Services(LanguagePackRegistry.load(sources), FixerRegistry.from_entry_points())


def select_rtl_display_layout(services: Services) -> KeyboardLayout | None:
    """Return the first right-to-left keyboard layout declared by a loaded language pack."""
    for pack in services.packs.packs:
        if pack.script.direction is TextDirection.RTL and pack.swap_layouts is not None:
            for layout in pack.swap_layouts:
                if any(
                    pack.script.is_script_letter(char)
                    for _, output in layout.items()
                    for char in output
                ):
                    return layout
    return None


def _convert_between_layouts(source: KeyboardLayout, target: KeyboardLayout, text: str) -> str:
    return LayoutConversion(source, target).convert(text)


def _unsupported_desktop_runtime(
    platform_name: str,
    display_layout: KeyboardLayout | None,
    settings_path: Path,
) -> DesktopRuntime:
    logger.info(
        "wrong-layout global hotkey is not supported on platform %s; starting without hotkey",
        platform_name,
    )
    return DesktopRuntime(
        settings_store=TomlSettingsStore(settings_path),
        history=FixHistory(),
        undo_service=None,
        hotkey_controller=None,
        display_layout=display_layout,
        dispatch_native_message=None,
        close=lambda: None,
    )


if sys.platform == "win32":
    from sahh.adapters.windows.clipboard import WindowsClipboard
    from sahh.adapters.windows.focus import WindowsFocusTracker
    from sahh.adapters.windows.hotkey import WindowsHotkeyBackend
    from sahh.adapters.windows.input import WindowsInputInjector, WindowsKeyStateReader
    from sahh.adapters.windows.layout import WindowsLayoutProvider, WindowsLayoutSwitcher
    from sahh.adapters.windows.native import (
        Win32ClipboardApi,
        Win32FocusApi,
        Win32HotkeyApi,
        Win32InputApi,
        Win32LayoutApi,
        Win32MessageWaitApi,
        extract_wm_hotkey_id,
    )
    from sahh.adapters.windows.waiting import SentMessagePumpingSleeper

    def _build_platform_desktop_runtime(
        services: Services,
        hooks: DesktopHooks,
        display_layout: KeyboardLayout | None,
    ) -> DesktopRuntime:
        clipboard = WindowsClipboard(Win32ClipboardApi())
        hotkey_backend = WindowsHotkeyBackend(Win32HotkeyApi())
        input_api = Win32InputApi()
        input_injector = WindowsInputInjector(input_api)
        layout_api = Win32LayoutApi()
        layout_provider = WindowsLayoutProvider(layout_api)
        focus_tracker = WindowsFocusTracker(Win32FocusApi())
        settings_store = TomlSettingsStore(hooks.settings_path)
        history = FixHistory()
        undo_service = UndoService(history, clipboard)

        fix_service = LayoutFixService(
            LayoutFixDependencies(
                pack_layouts=services.packs.layouts,
                layout_provider=layout_provider,
                clipboard=clipboard,
                input_injector=input_injector,
                focus_tracker=focus_tracker,
                target_picker=hooks.target_picker,
                notifier=hooks.notifier,
                history=history,
                undo_service=undo_service,
                converter=_convert_between_layouts,
                key_state=WindowsKeyStateReader(input_api),
                layout_switcher=WindowsLayoutSwitcher(layout_api),
                settings_store=settings_store,
                sleep=SentMessagePumpingSleeper(Win32MessageWaitApi()).sleep,
            )
        )

        def run_trigger() -> None:
            fix_service.trigger(controller.active_hotkey)

        controller = LayoutHotkeyController(
            backend=hotkey_backend,
            settings_store=settings_store,
            notifier=hooks.notifier,
            on_triggered=run_trigger,
        )

        def dispatch_native_message(address: int) -> bool:
            hotkey_id = extract_wm_hotkey_id(address)
            if hotkey_id is None:
                return False
            hotkey_backend.dispatch(hotkey_id)
            return True

        def close() -> None:
            controller.stop()
            clipboard.close()

        return DesktopRuntime(
            settings_store=settings_store,
            history=history,
            undo_service=undo_service,
            hotkey_controller=controller,
            display_layout=display_layout,
            dispatch_native_message=dispatch_native_message,
            close=close,
        )
else:

    def _build_platform_desktop_runtime(
        services: Services,
        hooks: DesktopHooks,
        display_layout: KeyboardLayout | None,
    ) -> DesktopRuntime:
        del services
        return _unsupported_desktop_runtime(hooks.platform, display_layout, hooks.settings_path)


def build_desktop_runtime(services: Services, hooks: DesktopHooks) -> DesktopRuntime:
    """Wire the wrong-layout hotkey flow on Windows, or disable it cleanly elsewhere."""
    display_layout = select_rtl_display_layout(services)
    if hooks.platform != "win32":
        return _unsupported_desktop_runtime(hooks.platform, display_layout, hooks.settings_path)
    return _build_platform_desktop_runtime(services, hooks, display_layout)
