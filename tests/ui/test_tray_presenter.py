import logging
from importlib import metadata

import pytest

from sahh.core.hotkey import DEFAULT_LAYOUT_SWAP_HOTKEY, Hotkey, Modifier
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.ui.presenters.history import RECENT_FIXES_TEXT
from sahh.ui.presenters.tray import (
    ABOUT_TEXT,
    FIX_CLIPBOARD_TEXT,
    REPORT_BUG_TEXT,
    SETTINGS_TEXT,
    MenuItemViewModel,
    SystemTheme,
    TrayHotkeyBinding,
    TrayIconVariant,
    TrayPresenter,
    icon_for_theme,
)
from tests.ui.fakes import FakeThemeSource, FakeTrayView

ARABIC_LAYOUT = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("E00", 1): "\u0630"})


def test_light_theme_chooses_black_tray_icon() -> None:
    assert icon_for_theme(SystemTheme.LIGHT) is TrayIconVariant.BLACK


def test_dark_theme_chooses_white_tray_icon() -> None:
    assert icon_for_theme(SystemTheme.DARK) is TrayIconVariant.WHITE


def test_start_renders_version_header_recent_fixes_settings_and_quit() -> None:
    view = FakeTrayView()
    theme_source = FakeThemeSource(SystemTheme.LIGHT)
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=lambda: None,
        version_label="Sahh 1.2.3",
    )

    presenter.start()

    assert len(view.rendered) == 1
    model = view.latest
    assert model.icon_variant is TrayIconVariant.BLACK
    assert model.tooltip == "Sahh 1.2.3"
    assert model.header_item.text == "Sahh 1.2.3"
    assert not model.header_item.enabled
    assert model.fix_clipboard_item.text == FIX_CLIPBOARD_TEXT
    assert not model.fix_clipboard_item.enabled
    assert model.recent_fixes_item.text == RECENT_FIXES_TEXT
    assert model.recent_fixes_item.enabled
    assert model.settings_item.text == SETTINGS_TEXT
    assert model.settings_item.enabled
    assert model.quit_item.text == "Quit"
    assert model.quit_item.enabled


def test_theme_change_updates_rendered_icon_variant_live() -> None:
    view = FakeTrayView()
    theme_source = FakeThemeSource(SystemTheme.LIGHT)
    presenter = TrayPresenter(
        view=view,
        theme_source=theme_source,
        on_quit=lambda: None,
        version_label="Sahh 0.1.0",
    )
    presenter.start()

    theme_source.set_theme(SystemTheme.DARK)
    theme_source.set_theme(SystemTheme.LIGHT)

    assert [model.icon_variant for model in view.rendered] == [
        TrayIconVariant.BLACK,
        TrayIconVariant.WHITE,
        TrayIconVariant.BLACK,
    ]


def test_request_quit_and_request_open_settings_invoke_callbacks(
    caplog: pytest.LogCaptureFixture,
) -> None:
    quit_calls = 0
    settings_calls = 0

    def record_quit() -> None:
        nonlocal quit_calls
        quit_calls += 1

    def record_settings() -> None:
        nonlocal settings_calls
        settings_calls += 1

    presenter = TrayPresenter(
        view=FakeTrayView(),
        theme_source=FakeThemeSource(),
        on_quit=record_quit,
        on_open_settings=record_settings,
        version_label="Sahh 0.1.0",
    )
    presenter.request_open_settings()
    assert settings_calls == 1

    with caplog.at_level(logging.INFO, logger="sahh.ui.presenters.tray"):
        presenter.request_quit()
    assert quit_calls == 1
    assert any("quit" in record.message.lower() for record in caplog.records)

    # Without an on_open_settings callback, requesting settings is a safe no-op.
    TrayPresenter(
        view=FakeTrayView(),
        theme_source=FakeThemeSource(),
        on_quit=lambda: None,
    ).request_open_settings()


def test_presenter_defaults_version_label_from_package_metadata(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(metadata, "version", lambda _name: "2.4.0")
    view = FakeTrayView()
    presenter = TrayPresenter(
        view=view,
        theme_source=FakeThemeSource(),
        on_quit=lambda: None,
    )
    presenter.start()
    assert view.latest.header_item.text == "Sahh 2.4.0"


def test_displays_arabic_hotkey_and_updates_when_set_active_hotkey_is_called() -> None:
    view = FakeTrayView()
    rebound = Hotkey(Modifier.CTRL | Modifier.ALT, "K")
    presenter = TrayPresenter(
        view=view,
        theme_source=FakeThemeSource(),
        on_quit=lambda: None,
        version_label="Sahh 0.1.0",
    )
    presenter.configure_hotkey(
        TrayHotkeyBinding(
            supported=True,
            initial_hotkey=DEFAULT_LAYOUT_SWAP_HOTKEY,
            display_layout=ARABIC_LAYOUT,
        )
    )
    presenter.start()

    assert view.latest.hotkey_status_item.text == "Wrong-layout fix: Ctrl+\u0630"
    assert not view.latest.hotkey_status_item.enabled

    presenter.set_active_hotkey(rebound)
    assert view.latest.hotkey_status_item.text == "Wrong-layout fix: Ctrl+Alt+K"

    presenter.set_active_hotkey(None)
    assert view.latest.hotkey_status_item.text == "Wrong-layout fix: not set"


def test_handles_unset_or_unsupported_platform_hotkey_states() -> None:
    unset_view = FakeTrayView()
    unset_presenter = TrayPresenter(
        view=unset_view,
        theme_source=FakeThemeSource(),
        on_quit=lambda: None,
    )
    unset_presenter.configure_hotkey(TrayHotkeyBinding(supported=True, initial_hotkey=None))
    unset_presenter.start()
    assert "not set" in unset_view.latest.hotkey_status_item.text
    assert unset_view.latest.settings_item.enabled

    linux_view = FakeTrayView()
    linux_presenter = TrayPresenter(
        view=linux_view,
        theme_source=FakeThemeSource(),
        on_quit=lambda: None,
    )
    linux_presenter.configure_hotkey(TrayHotkeyBinding(supported=False))
    linux_presenter.start()
    assert "unavailable" in linux_view.latest.hotkey_status_item.text
    assert linux_view.latest.settings_item.enabled


def test_fix_clipboard_runs_the_repair_and_shows_its_hotkey() -> None:
    view = FakeTrayView()
    calls: list[str] = []
    presenter = TrayPresenter(
        view=view,
        theme_source=FakeThemeSource(SystemTheme.LIGHT),
        on_quit=lambda: None,
    )
    presenter.configure_fix_clipboard(lambda: calls.append("fix"))
    presenter.configure_hotkey(TrayHotkeyBinding(display_layout=ARABIC_LAYOUT))
    presenter.start()
    assert view.latest.fix_clipboard_item == MenuItemViewModel(FIX_CLIPBOARD_TEXT, enabled=True)

    presenter.set_clipboard_hotkey(Hotkey(Modifier.CTRL | Modifier.ALT, "Backquote"))
    presenter.request_fix_clipboard()

    assert view.latest.fix_clipboard_item.text == "Fix clipboard\tCtrl+Alt+\u0630"
    assert calls == ["fix"]


def test_fix_clipboard_without_a_handler_does_nothing() -> None:
    presenter = TrayPresenter(
        view=FakeTrayView(), theme_source=FakeThemeSource(SystemTheme.LIGHT), on_quit=lambda: None
    )
    presenter.request_fix_clipboard()


def test_about_and_report_a_bug_are_disabled_until_they_are_configured() -> None:
    view = FakeTrayView()
    presenter = TrayPresenter(view=view, theme_source=FakeThemeSource(), on_quit=lambda: None)

    presenter.start()

    assert view.latest.about_item == MenuItemViewModel(text=ABOUT_TEXT, enabled=False)
    assert view.latest.report_bug_item == MenuItemViewModel(text=REPORT_BUG_TEXT, enabled=False)


def test_configured_about_and_report_a_bug_are_enabled_and_forwarded() -> None:
    view = FakeTrayView()
    calls: list[str] = []
    presenter = TrayPresenter(view=view, theme_source=FakeThemeSource(), on_quit=lambda: None)
    presenter.configure_about(lambda: calls.append("about"))
    presenter.configure_report_bug(lambda: calls.append("bug"))

    presenter.start()
    presenter.request_about()
    presenter.request_report_bug()

    assert view.latest.about_item.enabled
    assert view.latest.report_bug_item.enabled
    assert calls == ["about", "bug"]


def test_requests_without_a_callback_do_nothing() -> None:
    presenter = TrayPresenter(
        view=FakeTrayView(), theme_source=FakeThemeSource(), on_quit=lambda: None
    )

    presenter.request_about()
    presenter.request_report_bug()
