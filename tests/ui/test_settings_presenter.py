from dataclasses import dataclass, field

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.settings import AppSettings
from sahh.ui.presenters.settings import (
    HOTKEY_UNAVAILABLE_ERROR,
    SWITCH_LAYOUT_LABEL,
    WRONG_LAYOUT_SECTION_TITLE,
    SettingsWindowPresenter,
    WrongLayoutSectionPresenter,
    WrongLayoutSectionViewModel,
)

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "\u0630"})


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
class FakeHotkeyRebinder:
    active: Hotkey | None = DEFAULT_LAYOUT_SWAP_HOTKEY
    taken: set[Hotkey] = field(default_factory=set)
    store: FakeSettingsStore | None = None

    @property
    def active_hotkey(self) -> Hotkey | None:
        return self.active

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        if new_hotkey in self.taken:
            return f"{new_hotkey} is already in use"
        self.active = new_hotkey
        if self.store is not None:
            self.store.save(
                AppSettings(
                    layout_swap_hotkey=new_hotkey,
                    switch_layout_after_conversion=self.store.load().switch_layout_after_conversion,
                )
            )
        return None


@dataclass
class FakeWrongLayoutView:
    rendered: list[WrongLayoutSectionViewModel] = field(default_factory=list)

    def render_section(self, model: WrongLayoutSectionViewModel) -> None:
        self.rendered.append(model)

    @property
    def latest(self) -> WrongLayoutSectionViewModel:
        return self.rendered[-1]


@dataclass
class FakeSettingsWindowView:
    open_state: bool = False
    present_calls: int = 0

    def is_open(self) -> bool:
        return self.open_state

    def present(self) -> None:
        self.open_state = True
        self.present_calls += 1


@dataclass
class StubSectionController:
    load_calls: int = 0

    def load(self) -> None:
        self.load_calls += 1


def test_wrong_layout_section_loads_current_settings_and_persists_switch_toggle_immediately() -> (
    None
):
    custom_hotkey = Hotkey(Modifier.CTRL | Modifier.SHIFT, "L")
    store = FakeSettingsStore(
        AppSettings(layout_swap_hotkey=custom_hotkey, switch_layout_after_conversion=True)
    )
    rebinder = FakeHotkeyRebinder(active=custom_hotkey, store=store)
    view = FakeWrongLayoutView()
    presenter = WrongLayoutSectionPresenter(
        view=view,
        settings_store=store,
        hotkey_rebinder=rebinder,
        display_layout=ARABIC_LAYOUT,
    )

    presenter.load()
    loaded = view.rendered[-1]
    assert loaded.title == WRONG_LAYOUT_SECTION_TITLE
    assert loaded.active_hotkey == custom_hotkey
    assert loaded.hotkey_enabled
    assert loaded.hotkey_error == ""
    assert loaded.switch_layout_label == SWITCH_LAYOUT_LABEL
    assert loaded.switch_layout_checked
    assert store.saved == []

    presenter.set_switch_layout_after_conversion(enabled=False)
    toggled = view.rendered[-1]
    assert not toggled.switch_layout_checked
    assert store.saved == [
        AppSettings(layout_swap_hotkey=custom_hotkey, switch_layout_after_conversion=False)
    ]


def test_hotkey_apply_persists_immediately_and_conflict_keeps_previous_with_error() -> None:
    taken = Hotkey(Modifier.CTRL | Modifier.ALT, "Backquote")
    replacement = Hotkey(Modifier.CTRL | Modifier.ALT, "K")
    store = FakeSettingsStore(AppSettings(switch_layout_after_conversion=False))
    rebinder = FakeHotkeyRebinder(
        active=DEFAULT_LAYOUT_SWAP_HOTKEY,
        taken={taken},
        store=store,
    )
    observed_hotkeys: list[Hotkey | None] = []
    view = FakeWrongLayoutView()
    presenter = WrongLayoutSectionPresenter(
        view=view,
        settings_store=store,
        hotkey_rebinder=rebinder,
        display_layout=ARABIC_LAYOUT,
        on_hotkey_changed=observed_hotkeys.append,
    )
    presenter.load()

    assert not presenter.apply_hotkey(taken)
    assert view.latest.active_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY
    assert "Ctrl+Alt+\u0630" in view.latest.hotkey_error
    assert "already in use" in view.latest.hotkey_error
    assert observed_hotkeys == []
    assert store.saved == []

    # Toggling the checkbox while a registration error is visible preserves the error and hotkey.
    presenter.set_switch_layout_after_conversion(enabled=True)
    assert view.latest.switch_layout_checked
    assert "already in use" in view.latest.hotkey_error
    assert view.latest.active_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY

    assert presenter.apply_hotkey(replacement)
    assert view.latest.active_hotkey == replacement
    assert view.latest.hotkey_error == ""
    assert observed_hotkeys == [replacement]
    assert store.settings == AppSettings(
        layout_swap_hotkey=replacement, switch_layout_after_conversion=True
    )


def test_restores_active_hotkey_after_abandoned_edit_and_disables_when_unsupported() -> None:
    store = FakeSettingsStore()
    rebinder = FakeHotkeyRebinder(active=DEFAULT_LAYOUT_SWAP_HOTKEY, store=store)
    view = FakeWrongLayoutView()
    presenter = WrongLayoutSectionPresenter(
        view=view,
        settings_store=store,
        hotkey_rebinder=rebinder,
    )
    presenter.load()
    count_before = len(view.rendered)
    presenter.restore_active_hotkey()
    assert len(view.rendered) == count_before + 1
    assert view.latest.active_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY

    unsupported_view = FakeWrongLayoutView()
    unsupported_presenter = WrongLayoutSectionPresenter(
        view=unsupported_view,
        settings_store=store,
        hotkey_rebinder=None,
    )
    unsupported_presenter.load()
    assert not unsupported_view.latest.hotkey_enabled
    assert unsupported_view.latest.active_hotkey is None
    assert unsupported_view.latest.hotkey_error == HOTKEY_UNAVAILABLE_ERROR
    assert not unsupported_presenter.apply_hotkey(Hotkey(Modifier.CTRL, "K"))


def test_settings_window_presenter_loads_all_sections_on_closed_open_and_focuses_when_open() -> (
    None
):
    window = FakeSettingsWindowView()
    wrong_layout = StubSectionController()
    future_clipboard_section = StubSectionController()
    presenter = SettingsWindowPresenter(
        window=window,
        sections=(wrong_layout, future_clipboard_section),
    )

    presenter.open()
    assert window.open_state
    assert window.present_calls == 1
    assert wrong_layout.load_calls == 1
    assert future_clipboard_section.load_calls == 1

    # Opening while already open brings the existing window to the front without reloading.
    presenter.open()
    assert window.present_calls == 2
    assert wrong_layout.load_calls == 1
    assert future_clipboard_section.load_calls == 1

    # Closing and opening again reloads fresh settings across every section.
    window.open_state = False
    presenter.open()
    assert window.present_calls == 3
    assert wrong_layout.load_calls == 2
    assert future_clipboard_section.load_calls == 2
