from collections.abc import Callable
from dataclasses import dataclass, field

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.settings import AppSettings
from sahh.errors import HotkeyRegistrationError


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)
    saved: list[AppSettings] = field(default_factory=list)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings
        self.saved.append(settings)


@dataclass
class FakeHotkeyBackend:
    taken: set[Hotkey] = field(default_factory=set)
    registered: dict[Hotkey, Callable[[], None]] = field(default_factory=dict)

    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
        if hotkey in self.taken or hotkey in self.registered:
            message = f"{hotkey} is taken"
            raise HotkeyRegistrationError(message)
        self.registered[hotkey] = callback

    def unregister(self, hotkey: Hotkey) -> None:
        self.registered.pop(hotkey, None)


@dataclass
class FakeNotifier:
    messages: list[tuple[str, str]] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        self.messages.append((title, message))


def test_starts_with_persisted_hotkey_and_dispatches_callback() -> None:
    triggered = 0

    def on_hotkey() -> None:
        nonlocal triggered
        triggered += 1

    initial = Hotkey(Modifier.CTRL | Modifier.ALT, "K")
    store = FakeSettingsStore(AppSettings(layout_swap_hotkey=initial))
    backend = FakeHotkeyBackend()
    notifier = FakeNotifier()
    controller = LayoutHotkeyController(
        backend=backend, settings_store=store, notifier=notifier, on_triggered=on_hotkey
    )

    assert controller.start() == initial
    assert controller.active_hotkey == initial
    backend.registered[initial]()
    assert triggered == 1
    assert notifier.messages == []


def test_re_registers_new_hotkey_and_unregisters_previous_without_restart() -> None:
    backend = FakeHotkeyBackend()
    store = FakeSettingsStore()
    notifier = FakeNotifier()
    controller = LayoutHotkeyController(
        backend=backend, settings_store=store, notifier=notifier, on_triggered=lambda: None
    )
    assert controller.start() == DEFAULT_LAYOUT_SWAP_HOTKEY

    replacement = Hotkey(Modifier.CTRL | Modifier.SHIFT, "F9")
    assert controller.change_hotkey(replacement)
    assert controller.active_hotkey == replacement
    assert set(backend.registered) == {replacement}
    assert store.settings.layout_swap_hotkey == replacement

    # Saving the same active hotkey keeps it registered without error.
    assert controller.change_hotkey(replacement)
    assert set(backend.registered) == {replacement}


def test_stop_unregisters_active_hotkey() -> None:
    backend = FakeHotkeyBackend()
    controller = LayoutHotkeyController(
        backend=backend,
        settings_store=FakeSettingsStore(),
        notifier=FakeNotifier(),
        on_triggered=lambda: None,
    )
    controller.start()
    controller.stop()
    assert controller.active_hotkey is None
    assert backend.registered == {}


def test_keeps_previous_working_hotkey_and_notifies_when_new_one_is_taken() -> None:
    taken = Hotkey(Modifier.CTRL | Modifier.ALT, "T")
    backend = FakeHotkeyBackend(taken={taken})
    store = FakeSettingsStore()
    notifier = FakeNotifier()
    controller = LayoutHotkeyController(
        backend=backend, settings_store=store, notifier=notifier, on_triggered=lambda: None
    )
    assert controller.start() == DEFAULT_LAYOUT_SWAP_HOTKEY

    assert not controller.change_hotkey(taken)
    assert controller.active_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY
    assert set(backend.registered) == {DEFAULT_LAYOUT_SWAP_HOTKEY}
    assert store.saved == []
    assert len(notifier.messages) == 1


def test_startup_conflict_leaves_no_active_hotkey_and_notifies_user() -> None:
    backend = FakeHotkeyBackend(taken={DEFAULT_LAYOUT_SWAP_HOTKEY})
    store = FakeSettingsStore()
    notifier = FakeNotifier()
    controller = LayoutHotkeyController(
        backend=backend, settings_store=store, notifier=notifier, on_triggered=lambda: None
    )

    assert controller.start() is None
    assert controller.active_hotkey is None
    assert len(notifier.messages) == 1


def test_changing_the_hotkey_keeps_the_other_settings() -> None:
    store = FakeSettingsStore(AppSettings(switch_layout_after_conversion=False))
    controller = LayoutHotkeyController(
        backend=FakeHotkeyBackend(),
        settings_store=store,
        notifier=FakeNotifier(),
        on_triggered=lambda: None,
    )
    controller.start()

    assert controller.change_hotkey(Hotkey.parse("Ctrl+Shift+L"))

    assert store.saved[-1] == AppSettings(
        layout_swap_hotkey=Hotkey.parse("Ctrl+Shift+L"), switch_layout_after_conversion=False
    )


def test_try_change_hotkey_returns_error_without_tray_notification_and_keeps_active() -> None:
    taken = Hotkey(Modifier.CTRL | Modifier.ALT, "T")
    backend = FakeHotkeyBackend(taken={taken})
    store = FakeSettingsStore()
    notifier = FakeNotifier()
    controller = LayoutHotkeyController(
        backend=backend, settings_store=store, notifier=notifier, on_triggered=lambda: None
    )
    assert controller.start() == DEFAULT_LAYOUT_SWAP_HOTKEY

    error = controller.try_change_hotkey(taken)
    assert error is not None
    assert "taken" in error
    assert controller.active_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY
    assert set(backend.registered) == {DEFAULT_LAYOUT_SWAP_HOTKEY}
    assert store.saved == []
    assert notifier.messages == []

    replacement = Hotkey(Modifier.CTRL | Modifier.ALT, "K")
    assert controller.try_change_hotkey(replacement) is None
    assert controller.active_hotkey == replacement
    assert set(backend.registered) == {replacement}
    assert store.settings.layout_swap_hotkey == replacement
    assert controller.try_change_hotkey(replacement) is None
