from dataclasses import dataclass, field

from sahh.core.hotkey import DEFAULT_CLIPBOARD_REPAIR_HOTKEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.core.policy import ClipboardMode
from sahh.core.settings import AppSettings
from sahh.ui.presenters.clipboard_settings import (
    CLIPBOARD_REPAIR_SECTION_TITLE,
    MODE_TEXTS,
    ClipboardRepairSectionPresenter,
    ClipboardRepairSectionViewModel,
)
from sahh.ui.presenters.settings import HOTKEY_UNAVAILABLE_ERROR, SettingsSectionController

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "ذ"})
CUSTOM = Hotkey(Modifier.CTRL | Modifier.SHIFT, "F9")


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


@dataclass
class FakeRebinder:
    active: Hotkey | None = DEFAULT_CLIPBOARD_REPAIR_HOTKEY
    taken: set[Hotkey] = field(default_factory=set)

    @property
    def active_hotkey(self) -> Hotkey | None:
        return self.active

    def try_change_hotkey(self, new_hotkey: Hotkey) -> str | None:
        if new_hotkey in self.taken:
            return f"{new_hotkey} is already in use"
        self.active = new_hotkey
        return None


@dataclass
class FakeSectionView:
    rendered: list[ClipboardRepairSectionViewModel] = field(default_factory=list)

    def render_section(self, model: ClipboardRepairSectionViewModel) -> None:
        self.rendered.append(model)


def _presenter(
    store: FakeSettingsStore | None = None,
    rebinder: FakeRebinder | None = None,
    changed: list[Hotkey | None] | None = None,
) -> tuple[ClipboardRepairSectionPresenter, FakeSectionView, FakeSettingsStore]:
    view = FakeSectionView()
    store = store if store is not None else FakeSettingsStore()
    presenter = ClipboardRepairSectionPresenter(
        view=view,
        settings_store=store,
        hotkey_rebinder=rebinder,
        display_layout=ARABIC_LAYOUT,
        on_hotkey_changed=None if changed is None else changed.append,
    )
    return presenter, view, store


def test_the_section_is_a_settings_section() -> None:
    presenter, view, _ = _presenter()
    # The annotation makes mypy check the protocol, which is not runtime checkable.
    section: SettingsSectionController = presenter
    section.load()
    assert len(view.rendered) == 1


def test_load_renders_the_saved_mode_thresholds_and_active_hotkey() -> None:
    store = FakeSettingsStore(
        AppSettings(
            clipboard_mode=ClipboardMode.AUTO_FIX,
            clipboard_ask_threshold=0.55,
            clipboard_auto_fix_threshold=0.9,
        )
    )
    presenter, view, _ = _presenter(store, FakeRebinder())

    presenter.load()

    model = view.rendered[-1]
    assert model.title == CLIPBOARD_REPAIR_SECTION_TITLE
    assert model.modes == tuple(MODE_TEXTS.items())
    assert [text for _, text in model.modes] == ["Off", "Ask first", "Auto-fix"]
    assert model.selected_mode is ClipboardMode.AUTO_FIX
    assert (model.ask_threshold_percent, model.auto_fix_threshold_percent) == (55, 90)
    assert model.active_hotkey == DEFAULT_CLIPBOARD_REPAIR_HOTKEY
    assert model.hotkey_enabled
    assert model.hotkey_error == ""


def test_changes_are_saved_at_once_and_keep_the_other_settings() -> None:
    store = FakeSettingsStore(AppSettings(switch_layout_after_conversion=False))
    presenter, view, _ = _presenter(store, FakeRebinder())
    presenter.load()

    presenter.set_mode(ClipboardMode.OFF)
    presenter.set_ask_threshold_percent(70)
    presenter.set_auto_fix_threshold_percent(95)

    assert store.settings == AppSettings(
        switch_layout_after_conversion=False,
        clipboard_mode=ClipboardMode.OFF,
        clipboard_ask_threshold=0.7,
        clipboard_auto_fix_threshold=0.95,
    )
    assert view.rendered[-1].ask_threshold_percent == 70


def test_a_threshold_percent_out_of_range_is_clamped() -> None:
    presenter, _, store = _presenter()
    presenter.set_ask_threshold_percent(0)
    presenter.set_auto_fix_threshold_percent(140)
    assert store.settings.clipboard_ask_threshold == 0.01
    assert store.settings.clipboard_auto_fix_threshold == 1.0


def test_a_new_hotkey_is_applied_and_reported() -> None:
    changed: list[Hotkey | None] = []
    presenter, view, _ = _presenter(rebinder=FakeRebinder(), changed=changed)

    assert presenter.apply_hotkey(CUSTOM)

    assert changed == [CUSTOM]
    assert view.rendered[-1].active_hotkey == CUSTOM


def test_a_taken_hotkey_shows_the_conflict_and_keeps_the_previous_one() -> None:
    presenter, view, _ = _presenter(rebinder=FakeRebinder(taken={CUSTOM}))

    assert not presenter.apply_hotkey(CUSTOM)

    model = view.rendered[-1]
    assert model.active_hotkey == DEFAULT_CLIPBOARD_REPAIR_HOTKEY
    assert model.hotkey_error.startswith("Could not register Ctrl+Shift+F9")
    presenter.restore_active_hotkey()
    assert view.rendered[-1].hotkey_error == model.hotkey_error


def test_without_global_hotkeys_the_recorder_is_disabled() -> None:
    presenter, view, _ = _presenter(rebinder=None)
    presenter.load()
    assert not presenter.apply_hotkey(CUSTOM)
    model = view.rendered[-1]
    assert not model.hotkey_enabled
    assert model.hotkey_error == HOTKEY_UNAVAILABLE_ERROR
    assert model.active_hotkey is None
