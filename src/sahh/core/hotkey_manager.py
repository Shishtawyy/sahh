"""Lifecycle and live re-registration of the wrong-layout global hotkey."""

import logging
from collections.abc import Callable
from dataclasses import replace

from sahh.core.hotkey import Hotkey
from sahh.core.ports import HotkeyBackend, Notifier, SettingsStore
from sahh.errors import HotkeyRegistrationError

logger = logging.getLogger(__name__)

NOTIFICATION_TITLE = "Sahh"


class LayoutHotkeyController:
    """Loads, registers and updates the global wrong-layout shortcut without restarting."""

    def __init__(
        self,
        backend: HotkeyBackend,
        settings_store: SettingsStore,
        notifier: Notifier,
        on_triggered: Callable[[], None],
    ) -> None:
        """Create a controller for the wrong-layout hotkey."""
        self._backend = backend
        self._settings = settings_store
        self._notifier = notifier
        self._on_triggered = on_triggered
        self._active_hotkey: Hotkey | None = None

    @property
    def active_hotkey(self) -> Hotkey | None:
        """Currently registered global hotkey, or ``None`` if none is active."""
        return self._active_hotkey

    def start(self) -> Hotkey | None:
        """Load the saved hotkey and register it, notifying the user on conflict."""
        desired = self._settings.load().layout_swap_hotkey
        try:
            self._backend.register(desired, self._on_triggered)
        except HotkeyRegistrationError as error:
            logger.warning("cannot register startup hotkey %s: %s", desired, error)
            self._notifier.notify(
                NOTIFICATION_TITLE,
                f"Could not register {desired}: {error}. Choose another shortcut from the tray.",
            )
            self._active_hotkey = None
            return None
        self._active_hotkey = desired
        logger.info("registered wrong-layout hotkey %s", desired)
        return desired

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        """Switch to ``new_hotkey`` and persist it; return the failure detail on conflict."""
        if self._active_hotkey == new_hotkey:
            self._save_hotkey(new_hotkey)
            return None
        try:
            self._backend.register(new_hotkey, self._on_triggered)
        except HotkeyRegistrationError as error:
            logger.warning("cannot register replacement hotkey %s: %s", new_hotkey, error)
            return str(error)
        if self._active_hotkey is not None:
            self._backend.unregister(self._active_hotkey)
        self._active_hotkey = new_hotkey
        self._save_hotkey(new_hotkey)
        logger.info("updated wrong-layout hotkey to %s", new_hotkey)
        return None

    def change_hotkey(self, new_hotkey: Hotkey) -> bool:
        """Switch to ``new_hotkey`` and persist it, keeping any working hotkey on failure."""
        reason = self.try_change_hotkey(new_hotkey)
        if reason is not None:
            self._notifier.notify(
                NOTIFICATION_TITLE,
                f"Could not register {new_hotkey}: {reason}. Please choose another shortcut.",
            )
            return False
        return True

    def _save_hotkey(self, hotkey: Hotkey) -> None:
        self._settings.save(replace(self._settings.load(), layout_swap_hotkey=hotkey))

    def stop(self) -> None:
        """Unregister the active hotkey if one is held."""
        if self._active_hotkey is not None:
            self._backend.unregister(self._active_hotkey)
            self._active_hotkey = None
