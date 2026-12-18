"""Composition root: discovers language packs, fixer plugins and desktop adapters."""

from __future__ import annotations

import logging
import sys
from contextlib import nullcontext
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

    from sahh.core.fixer import Fixer
    from sahh.core.language_pack import LanguagePack
    from sahh.core.layout import KeyboardLayout
    from sahh.core.ports import (
        InputBox,
        Notifier,
        RepairPrompt,
        SettingsStore,
        TargetLayoutPicker,
    )
    from sahh.core.startup import StartupService

from sahh.adapters.settings import TomlSettingsStore
from sahh.core.clipboard_hotkey import ClipboardRepairHotkeyController
from sahh.core.clipboard_repair import ClipboardRepairService
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.history import FixHistory
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.input_box import InputBoxDependencies, InputBoxService
from sahh.core.input_box_hotkey import InputBoxHotkeyController
from sahh.core.layout_fix import LayoutFixDependencies, LayoutFixService
from sahh.core.links import GITHUB_UPDATES, STORE_UPDATES, UpdateChannel
from sahh.core.pack_registry import (
    DirectoryPackSource,
    LanguagePackRegistry,
    PackSource,
    entry_point_pack_sources,
)
from sahh.core.script import TextDirection
from sahh.core.shaping import ShapingMode
from sahh.core.undo import UndoService
from sahh.errors import PackSelectionError, SahhError
from sahh.fixers.layout_swap import LayoutConversion
from sahh.fixers.preshape import PreshapeFactory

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
        pack = self.select_pack(fixer_id, pack_id)
        return self.fixers.create(fixer_id, pack)

    def select_pack(self, fixer_id: str, pack_id: str | None = None) -> LanguagePack:
        """Return ``pack_id`` if given, or the single loaded pack compatible with ``fixer_id``."""
        if pack_id is not None:
            return self.packs.get(pack_id)
        return self._only_pack_for(fixer_id)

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
    repair_prompt: RepairPrompt | None = None
    input_box: InputBox | None = None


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
    clipboard_repair: ClipboardRepairService | None = None
    clipboard_hotkey_controller: ClipboardRepairHotkeyController | None = None
    startup: StartupService | None = None
    input_box_service: InputBoxService | None = None
    input_box_hotkey_controller: InputBoxHotkeyController | None = None
    update_channel: UpdateChannel = GITHUB_UPDATES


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


# The clipboard watcher offers only this fixer; the others report high confidence on any clean
# text of their script (docs/architecture.md, "Adding a fixer").
CLIPBOARD_FIXER_ID = "baked_repair"
PRESHAPE_FIXER_ID = "preshape"


def _clipboard_fixer(services: Services) -> Fixer | None:
    try:
        return services.create_fixer(CLIPBOARD_FIXER_ID)
    except SahhError as error:
        logger.warning("clipboard repair is off: %s", error)
        return None


def _preshape_fixers(services: Services) -> dict[ShapingMode, Fixer] | None:
    try:
        # The pack must declare the capability; each mode then gets its own fixer instance.
        pack = services.select_pack(PRESHAPE_FIXER_ID)
        return {mode: PreshapeFactory(mode).create(pack) for mode in ShapingMode}
    except SahhError as error:
        logger.warning("pre-shaping input box is off: %s", error)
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
    from sahh.adapters.windows.clipboard_watcher import WindowsClipboardWatcher
    from sahh.adapters.windows.focus import WindowsFocusTracker
    from sahh.adapters.windows.hotkey import WindowsHotkeyBackend
    from sahh.adapters.windows.input import WindowsInputInjector, WindowsKeyStateReader
    from sahh.adapters.windows.layout import WindowsLayoutProvider, WindowsLayoutSwitcher
    from sahh.adapters.windows.native import (
        Win32ClipboardApi,
        Win32ClipboardListenerApi,
        Win32FocusApi,
        Win32HotkeyApi,
        Win32InputApi,
        Win32LayoutApi,
        Win32MessageWaitApi,
        Win32PackageIdentityApi,
        Win32RunKeyApi,
        WinRtStartupTaskApi,
        extract_clipboard_update_window,
        extract_wm_hotkey_id,
    )
    from sahh.adapters.windows.package import has_package_identity
    from sahh.adapters.windows.startup import STARTUP_TASK_ID, select_startup
    from sahh.adapters.windows.waiting import SentMessagePumpingSleeper
    from sahh.core.clipboard_repair import ClipboardRepairDependencies

    @dataclass(frozen=True, slots=True)
    class _ClipboardRepairParts:
        """Shared desktop objects the clipboard repair is built on."""

        clipboard: WindowsClipboard
        history: FixHistory
        undo_service: UndoService
        settings_store: SettingsStore
        hotkey_backend: WindowsHotkeyBackend

    @dataclass(frozen=True, slots=True)
    class _ClipboardRepairWiring:
        service: ClipboardRepairService
        watcher: WindowsClipboardWatcher
        controller: ClipboardRepairHotkeyController

    def _build_clipboard_repair(
        services: Services, hooks: DesktopHooks, parts: _ClipboardRepairParts
    ) -> _ClipboardRepairWiring | None:
        fixer = _clipboard_fixer(services)
        if fixer is None or hooks.repair_prompt is None:
            return None
        watcher = WindowsClipboardWatcher(Win32ClipboardListenerApi())
        service = ClipboardRepairService(
            ClipboardRepairDependencies(
                clipboard=parts.clipboard,
                watcher=watcher,
                fixer=fixer,
                history=parts.history,
                undo_service=parts.undo_service,
                settings_store=parts.settings_store,
                prompt=hooks.repair_prompt,
                notifier=hooks.notifier,
            )
        )

        def run_clipboard_fix() -> None:
            service.fix_clipboard()

        controller = ClipboardRepairHotkeyController(
            backend=parts.hotkey_backend,
            settings_store=parts.settings_store,
            notifier=hooks.notifier,
            on_triggered=run_clipboard_fix,
        )
        return _ClipboardRepairWiring(service, watcher, controller)

    @dataclass(frozen=True, slots=True)
    class _InputBoxParts:
        """Shared desktop objects the pre-shaping input box is built on."""

        clipboard: WindowsClipboard
        input_injector: WindowsInputInjector
        focus_tracker: WindowsFocusTracker
        history: FixHistory
        settings_store: SettingsStore
        hotkey_backend: WindowsHotkeyBackend
        sleep: Callable[[float], None]

    @dataclass(frozen=True, slots=True)
    class _InputBoxWiring:
        service: InputBoxService
        controller: InputBoxHotkeyController

    def _build_input_box(
        services: Services,
        hooks: DesktopHooks,
        parts: _InputBoxParts,
        repair: _ClipboardRepairWiring | None,
    ) -> _InputBoxWiring | None:
        if hooks.input_box is None:
            return None
        fixers = _preshape_fixers(services)
        if fixers is None:
            return None
        service = InputBoxService(
            InputBoxDependencies(
                fixer_for_mode=fixers.__getitem__,
                input_box=hooks.input_box,
                clipboard=parts.clipboard,
                input_injector=parts.input_injector,
                focus_tracker=parts.focus_tracker,
                notifier=hooks.notifier,
                history=parts.history,
                settings_store=parts.settings_store,
                sleep=parts.sleep,
                suspend_clipboard_repair=(
                    nullcontext if repair is None else repair.service.suspended
                ),
            )
        )
        controller = InputBoxHotkeyController(
            backend=parts.hotkey_backend,
            settings_store=parts.settings_store,
            notifier=hooks.notifier,
            on_triggered=service.trigger,
        )
        return _InputBoxWiring(service, controller)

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
        sleep = SentMessagePumpingSleeper(Win32MessageWaitApi()).sleep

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
                sleep=sleep,
            )
        )

        def run_trigger() -> None:
            if repair is None:
                fix_service.trigger(controller.active_hotkey)
                return
            # The conversion's own clipboard changes are not copies to repair (docs/adr/0021).
            with repair.service.suspended():
                fix_service.trigger(controller.active_hotkey)

        controller = LayoutHotkeyController(
            backend=hotkey_backend,
            settings_store=settings_store,
            notifier=hooks.notifier,
            on_triggered=run_trigger,
        )
        repair = _build_clipboard_repair(
            services,
            hooks,
            _ClipboardRepairParts(clipboard, history, undo_service, settings_store, hotkey_backend),
        )
        input_box = _build_input_box(
            services,
            hooks,
            _InputBoxParts(
                clipboard=clipboard,
                input_injector=input_injector,
                focus_tracker=focus_tracker,
                history=history,
                settings_store=settings_store,
                hotkey_backend=hotkey_backend,
                sleep=sleep,
            ),
            repair,
        )

        def dispatch_native_message(address: int) -> bool:
            hotkey_id = extract_wm_hotkey_id(address)
            if hotkey_id is not None:
                hotkey_backend.dispatch(hotkey_id)
                return True
            window = extract_clipboard_update_window(address)
            return window is not None and repair is not None and repair.watcher.dispatch(window)

        def close() -> None:
            if input_box is not None:
                input_box.controller.stop()
                input_box.service.close()
            if repair is not None:
                repair.controller.stop()
                repair.service.stop()
            controller.stop()
            clipboard.close()

        packaged = has_package_identity(Win32PackageIdentityApi())

        return DesktopRuntime(
            settings_store=settings_store,
            history=history,
            undo_service=undo_service,
            hotkey_controller=controller,
            display_layout=display_layout,
            dispatch_native_message=dispatch_native_message,
            close=close,
            clipboard_repair=None if repair is None else repair.service,
            clipboard_hotkey_controller=None if repair is None else repair.controller,
            startup=select_startup(
                packaged=packaged,
                run_key=Win32RunKeyApi(),
                startup_task=lambda: WinRtStartupTaskApi(STARTUP_TASK_ID),
                executable=sys.executable,
                # PyInstaller sets sys.frozen; a source run would register the interpreter.
                frozen=bool(getattr(sys, "frozen", False)),
            ),
            input_box_service=None if input_box is None else input_box.service,
            input_box_hotkey_controller=None if input_box is None else input_box.controller,
            update_channel=STORE_UPDATES if packaged else GITHUB_UPDATES,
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
