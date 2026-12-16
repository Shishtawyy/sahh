from dataclasses import dataclass, field

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.ui.presenters.hotkey_recorder import (
    HotkeyRecorderPresenter,
    HotkeyRecorderViewModel,
)

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "\u0630"})


@dataclass
class FakeRecorderView:
    rendered: list[HotkeyRecorderViewModel] = field(default_factory=list)

    def apply_view_model(self, model: HotkeyRecorderViewModel) -> None:
        self.rendered.append(model)


def test_starts_with_formatted_initial_hotkey_or_none() -> None:
    view = FakeRecorderView()
    presenter = HotkeyRecorderPresenter(
        view, initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY, display_layout=ARABIC_LAYOUT
    )
    presenter.start()
    assert view.rendered[-1].hotkey_text == "Ctrl+\u0630"
    assert view.rendered[-1].can_save
    assert presenter.recorded_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY

    empty_view = FakeRecorderView()
    empty_presenter = HotkeyRecorderPresenter(empty_view, initial_hotkey=None)
    empty_presenter.start()
    assert empty_view.rendered[-1].hotkey_text == "Not set"
    assert not empty_view.rendered[-1].can_save


def test_modifier_only_stroke_previews_modifiers_and_retains_previous_hotkey() -> None:
    view = FakeRecorderView()
    presenter = HotkeyRecorderPresenter(
        view, initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY, display_layout=ARABIC_LAYOUT
    )
    presenter.start()

    presenter.record_stroke(Modifier.CTRL, None, modifier_only=True)
    assert "Ctrl+" in view.rendered[-1].hotkey_text
    assert presenter.recorded_hotkey == DEFAULT_LAYOUT_SWAP_HOTKEY


def test_rejects_missing_modifier_and_unsupported_keys() -> None:
    bare_view = FakeRecorderView()
    bare_presenter = HotkeyRecorderPresenter(
        bare_view, initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY, display_layout=ARABIC_LAYOUT
    )
    bare_presenter.start()
    bare_presenter.record_stroke(Modifier(0), "K")
    assert not bare_view.rendered[-1].can_save
    assert bare_presenter.recorded_hotkey is None
    assert "modifier" in bare_view.rendered[-1].status_text.lower()

    unsupported_view = FakeRecorderView()
    unsupported_presenter = HotkeyRecorderPresenter(
        unsupported_view, initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY, display_layout=ARABIC_LAYOUT
    )
    unsupported_presenter.start()
    unsupported_presenter.record_stroke(Modifier.CTRL, None)
    assert not unsupported_view.rendered[-1].can_save
    assert unsupported_presenter.recorded_hotkey is None
    assert "unsupported" in unsupported_view.rendered[-1].status_text.lower()


def test_records_valid_combination_formatted_for_display_layout() -> None:
    view = FakeRecorderView()
    presenter = HotkeyRecorderPresenter(view, display_layout=ARABIC_LAYOUT)
    presenter.start()
    presenter.record_stroke(Modifier.CTRL | Modifier.ALT, "Backquote")
    assert view.rendered[-1].can_save
    assert view.rendered[-1].hotkey_text == "Ctrl+Alt+\u0630"
    assert presenter.recorded_hotkey == Hotkey(Modifier.CTRL | Modifier.ALT, "Backquote")


def test_set_hotkey_restores_previous_or_unset_combination_with_custom_status() -> None:
    view = FakeRecorderView()
    presenter = HotkeyRecorderPresenter(view, display_layout=ARABIC_LAYOUT)
    presenter.start()
    presenter.record_stroke(Modifier(0), "K")
    after_invalid = presenter.recorded_hotkey
    assert after_invalid is None

    presenter.set_hotkey(DEFAULT_LAYOUT_SWAP_HOTKEY, status_text="Restored previous shortcut.")
    after_restore = presenter.recorded_hotkey
    assert after_restore == DEFAULT_LAYOUT_SWAP_HOTKEY
    assert view.rendered[-1].hotkey_text == "Ctrl+\u0630"
    assert view.rendered[-1].status_text == "Restored previous shortcut."
    assert view.rendered[-1].can_save

    presenter.set_hotkey(None)
    assert presenter.recorded_hotkey is None
    assert view.rendered[-1].hotkey_text == "Not set"
    assert not view.rendered[-1].can_save
