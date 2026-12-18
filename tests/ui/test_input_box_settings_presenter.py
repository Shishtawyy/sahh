from dataclasses import dataclass, field

from sahh.core.hotkey import BACKQUOTE_KEY, DEFAULT_INPUT_BOX_HOTKEY, Hotkey, Modifier
from sahh.core.layout import BASE_LEVEL, KeyboardLayout, KeyStroke
from sahh.core.policy import ClipboardMode
from sahh.core.settings import AppSettings
from sahh.core.shaping import ShapingMode
from sahh.ui.presenters.input_box_settings import (
    INPUT_BOX_HOTKEY_LABEL,
    INPUT_BOX_SECTION_TITLE,
    SHAPING_MODE_LABEL,
    SHAPING_MODE_TEXTS,
    InputBoxSectionPresenter,
    InputBoxSectionViewModel,
)
from sahh.ui.presenters.settings import HOTKEY_UNAVAILABLE_ERROR, SettingsSectionController

ARABIC_LAYOUT = KeyboardLayout(
    "ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", BASE_LEVEL): "ذ"}
)
CUSTOM = Hotkey(Modifier.CTRL | Modifier.ALT, "I")
ALT_BACKQUOTE = Hotkey(Modifier.CTRL | Modifier.ALT, BACKQUOTE_KEY)


@dataclass
class FakeSettingsStore:
    settings: AppSettings = field(default_factory=AppSettings)

    def load(self) -> AppSettings:
        return self.settings

    def save(self, settings: AppSettings) -> None:
        self.settings = settings


@dataclass
class FakeRebinder:
    active: Hotkey | None = DEFAULT_INPUT_BOX_HOTKEY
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
    rendered: list[InputBoxSectionViewModel] = field(default_factory=list)

    def render_section(self, model: InputBoxSectionViewModel) -> None:
        self.rendered.append(model)


def _presenter(
    store: FakeSettingsStore | None = None,
    rebinder: FakeRebinder | None = None,
    changed: list[Hotkey | None] | None = None,
) -> tuple[InputBoxSectionPresenter, FakeSectionView, FakeSettingsStore]:
    view = FakeSectionView()
    store = store if store is not None else FakeSettingsStore()
    presenter = InputBoxSectionPresenter(
        view=view,
        settings_store=store,
        hotkey_rebinder=rebinder,
        display_layout=ARABIC_LAYOUT,
        on_hotkey_changed=None if changed is None else changed.append,
    )
    return presenter, view, store


def test_the_section_is_a_settings_section() -> None:
    presenter, view, _ = _presenter()
    section: SettingsSectionController = presenter
    section.load()
    assert len(view.rendered) == 1


def test_load_renders_the_saved_shaping_mode_and_active_hotkey() -> None:
    store = FakeSettingsStore(AppSettings(input_box_mode=ShapingMode.SHAPE_ONLY))
    presenter, view, _ = _presenter(store, FakeRebinder())

    presenter.load()

    model = view.rendered[-1]
    assert model.title == INPUT_BOX_SECTION_TITLE
    assert model.hotkey_label == INPUT_BOX_HOTKEY_LABEL
    assert model.active_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert model.hotkey_enabled
    assert model.hotkey_error == ""
    assert model.mode_label == SHAPING_MODE_LABEL
    assert model.modes == tuple(SHAPING_MODE_TEXTS.items())
    assert [mode for mode, _ in model.modes] == [
        ShapingMode.SHAPE_AND_REVERSE,
        ShapingMode.SHAPE_ONLY,
    ]
    assert model.selected_mode is ShapingMode.SHAPE_ONLY


def test_mode_change_saves_immediately_and_preserves_other_settings() -> None:
    store = FakeSettingsStore(
        AppSettings(
            switch_layout_after_conversion=False,
            clipboard_mode=ClipboardMode.AUTO_FIX,
        )
    )
    presenter, view, _ = _presenter(store, FakeRebinder())
    presenter.load()

    presenter.set_mode(ShapingMode.SHAPE_ONLY)

    assert store.settings == AppSettings(
        switch_layout_after_conversion=False,
        clipboard_mode=ClipboardMode.AUTO_FIX,
        input_box_mode=ShapingMode.SHAPE_ONLY,
    )
    assert view.rendered[-1].selected_mode is ShapingMode.SHAPE_ONLY


def test_a_new_hotkey_is_applied_and_reported() -> None:
    changed: list[Hotkey | None] = []
    presenter, view, _ = _presenter(rebinder=FakeRebinder(), changed=changed)

    assert presenter.apply_hotkey(CUSTOM)

    assert changed == [CUSTOM]
    assert view.rendered[-1].active_hotkey == CUSTOM
    assert view.rendered[-1].hotkey_error == ""


def test_a_taken_hotkey_shows_layout_aware_conflict_and_keeps_the_previous_one() -> None:
    presenter, view, _ = _presenter(rebinder=FakeRebinder(taken={ALT_BACKQUOTE}))

    assert not presenter.apply_hotkey(ALT_BACKQUOTE)

    after_conflict = view.rendered[-1]
    assert after_conflict.active_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert after_conflict.hotkey_error.startswith("Could not register Ctrl+Alt+ذ")

    presenter.restore_active_hotkey()
    restored = view.rendered[-1]
    assert restored.active_hotkey == DEFAULT_INPUT_BOX_HOTKEY
    assert restored.hotkey_error == after_conflict.hotkey_error


def test_without_global_hotkeys_the_recorder_is_disabled() -> None:
    presenter, view, _ = _presenter(rebinder=None)

    presenter.load()
    assert not presenter.apply_hotkey(CUSTOM)

    model = view.rendered[-1]
    assert not model.hotkey_enabled
    assert model.hotkey_error == HOTKEY_UNAVAILABLE_ERROR
    assert model.active_hotkey is None
