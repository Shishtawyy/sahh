from sahh.core.clipboard_hotkey import ClipboardRepairHotkeyController
from sahh.core.hotkey import (
    DEFAULT_CLIPBOARD_REPAIR_HOTKEY,
    DEFAULT_INPUT_BOX_HOTKEY,
    DEFAULT_LAYOUT_SWAP_HOTKEY,
    Hotkey,
    Modifier,
)
from sahh.core.hotkey_manager import LayoutHotkeyController
from sahh.core.input_box_hotkey import InputBoxHotkeyController
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from tests.core.test_hotkey_manager import FakeHotkeyBackend, FakeNotifier, FakeSettingsStore

CUSTOM = Hotkey(Modifier.CTRL | Modifier.ALT, "I")


class Counter:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> None:
        self.calls += 1


def _controller(
    store: FakeSettingsStore | None = None, backend: FakeHotkeyBackend | None = None
) -> tuple[InputBoxHotkeyController, FakeHotkeyBackend, FakeNotifier, Counter]:
    backend = backend if backend is not None else FakeHotkeyBackend()
    notifier = FakeNotifier()
    counter = Counter()
    controller = InputBoxHotkeyController(
        backend=backend,
        settings_store=store if store is not None else FakeSettingsStore(),
        notifier=notifier,
        on_triggered=counter,
    )
    return controller, backend, notifier, counter


def test_starts_with_the_saved_input_box_hotkey_and_opens_the_box() -> None:
    controller, backend, notifier, counter = _controller(
        FakeSettingsStore(AppSettings(input_box_hotkey=CUSTOM))
    )

    assert controller.start() == CUSTOM
    assert controller.active_hotkey == CUSTOM
    backend.registered[CUSTOM]()
    assert counter.calls == 1
    assert notifier.messages == []


def test_starts_with_the_default_when_nothing_is_saved() -> None:
    controller, *_ = _controller()
    assert controller.start() == DEFAULT_INPUT_BOX_HOTKEY


def test_a_startup_conflict_leaves_no_hotkey_and_tells_the_user() -> None:
    backend = FakeHotkeyBackend(taken={DEFAULT_INPUT_BOX_HOTKEY})
    controller, _, notifier, _ = _controller(backend=backend)

    assert controller.start() is None
    assert controller.active_hotkey is None
    ((_, message),) = notifier.messages
    assert "Settings" in message


def test_changing_registers_the_new_hotkey_first_and_saves_only_that_setting() -> None:
    store = FakeSettingsStore(
        AppSettings(switch_layout_after_conversion=False, input_box_mode=ShapingMode.SHAPE_ONLY)
    )
    controller, backend, _, _ = _controller(store)
    controller.start()

    assert controller.try_change_hotkey(CUSTOM) is None

    assert set(backend.registered) == {CUSTOM}
    assert store.settings == AppSettings(
        switch_layout_after_conversion=False,
        input_box_hotkey=CUSTOM,
        input_box_mode=ShapingMode.SHAPE_ONLY,
    )


def test_saving_the_active_hotkey_again_registers_nothing_new() -> None:
    store = FakeSettingsStore()
    controller, backend, _, _ = _controller(store)
    controller.start()

    assert controller.try_change_hotkey(DEFAULT_INPUT_BOX_HOTKEY) is None

    assert set(backend.registered) == {DEFAULT_INPUT_BOX_HOTKEY}
    assert len(store.saved) == 1


def test_existing_hotkeys_are_refused_and_the_previous_one_kept() -> None:
    store = FakeSettingsStore()
    backend = FakeHotkeyBackend()
    LayoutHotkeyController(backend, store, FakeNotifier(), lambda: None).start()
    ClipboardRepairHotkeyController(backend, store, FakeNotifier(), lambda: None).start()
    controller, _, notifier, _ = _controller(store, backend)
    controller.start()

    assert not controller.change_hotkey(DEFAULT_LAYOUT_SWAP_HOTKEY)
    assert not controller.change_hotkey(DEFAULT_CLIPBOARD_REPAIR_HOTKEY)

    assert controller.active_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert store.settings.input_box_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert len(notifier.messages) == 2


def test_try_change_reports_a_conflict_without_a_tray_message() -> None:
    backend = FakeHotkeyBackend(taken={CUSTOM})
    controller, _, notifier, _ = _controller(backend=backend)
    controller.start()

    assert controller.try_change_hotkey(CUSTOM) is not None
    assert controller.active_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert notifier.messages == []


def test_change_after_a_failed_start_registers_the_new_hotkey() -> None:
    backend = FakeHotkeyBackend(taken={DEFAULT_INPUT_BOX_HOTKEY})
    controller, _, _, _ = _controller(backend=backend)
    controller.start()

    assert controller.change_hotkey(CUSTOM)
    assert controller.active_hotkey == CUSTOM


def test_stop_releases_the_hotkey_and_is_safe_to_repeat() -> None:
    controller, backend, _, _ = _controller()
    controller.start()

    controller.stop()
    controller.stop()

    assert backend.registered == {}
    assert controller.active_hotkey is None
