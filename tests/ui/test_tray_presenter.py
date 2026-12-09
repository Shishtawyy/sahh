import logging
from importlib import metadata

import pytest

from sahh.ui.presenters.tray import (
    SystemTheme,
    TrayIconVariant,
    TrayPresenter,
    icon_for_theme,
)
from tests.ui.fakes import FakeThemeSource, FakeTrayView


def test_light_theme_chooses_black_tray_icon() -> None:
    assert icon_for_theme(SystemTheme.LIGHT) is TrayIconVariant.BLACK


def test_dark_theme_chooses_white_tray_icon() -> None:
    assert icon_for_theme(SystemTheme.DARK) is TrayIconVariant.WHITE


def test_start_renders_version_header_disabled_placeholder_and_quit() -> None:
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
    assert model.placeholder_item.text
    assert not model.placeholder_item.enabled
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


def test_request_quit_invokes_quit_callback(caplog: pytest.LogCaptureFixture) -> None:
    quit_calls = 0

    def record_quit() -> None:
        nonlocal quit_calls
        quit_calls += 1

    presenter = TrayPresenter(
        view=FakeTrayView(),
        theme_source=FakeThemeSource(),
        on_quit=record_quit,
        version_label="Sahh 0.1.0",
    )
    with caplog.at_level(logging.INFO, logger="sahh.ui.presenters.tray"):
        presenter.request_quit()
    assert quit_calls == 1
    assert any("quit" in record.message.lower() for record in caplog.records)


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
