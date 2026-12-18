import pytest
from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from pytestqt.qtbot import QtBot

from sahh.core.links import RELEASES_URL, bug_report_url
from sahh.core.ports import UrlOpener
from sahh.ui.about_window import QtAboutWindow
from sahh.ui.presenters.about import AboutPresenter
from sahh.ui.url_opener import QtUrlOpener


class _Notifier:
    def __init__(self) -> None:
        self.shown: list[tuple[str, str]] = []

    def notify(self, title: str, message: str) -> None:
        self.shown.append((title, message))


class _Opener:
    def __init__(self) -> None:
        self.opened: list[str] = []

    def open_url(self, url: str) -> bool:
        self.opened.append(url)
        return True


def test_the_qt_opener_is_a_url_opener() -> None:
    assert isinstance(QtUrlOpener(), UrlOpener)


def test_the_qt_opener_hands_the_exact_address_to_the_desktop(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    received: list[QUrl] = []

    def fake_open_url(url: QUrl) -> bool:
        received.append(url)
        return True

    monkeypatch.setattr(QDesktopServices, "openUrl", fake_open_url)
    address = bug_report_url("0.1.0", "Windows 11 \u0630")

    assert QtUrlOpener().open_url(address)

    assert [bytes(url.toEncoded().data()).decode("ascii") for url in received] == [address]


def test_the_qt_opener_reports_a_refusal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda _url: False)

    assert not QtUrlOpener().open_url(RELEASES_URL)


def test_the_window_shows_the_version_and_a_check_for_updates_button(qtbot: QtBot) -> None:
    window = QtAboutWindow()
    qtbot.addWidget(window)
    opener = _Opener()
    presenter = AboutPresenter(window, opener, _Notifier(), "0.1.0")
    window.bind_presenter(presenter)

    presenter.open()

    assert window.isVisible()
    assert window.windowTitle() == "About Sahh"
    assert window.version_label.text() == "Version 0.1.0"
    assert window.check_button.text() == "Check for updates"
    assert window.note_label.text().startswith("Sahh makes no network requests")


def test_the_button_opens_the_releases_page(qtbot: QtBot) -> None:
    window = QtAboutWindow()
    qtbot.addWidget(window)
    opener = _Opener()
    presenter = AboutPresenter(window, opener, _Notifier(), "0.1.0")
    window.bind_presenter(presenter)
    presenter.open()

    window.check_button.click()

    assert opener.opened == [RELEASES_URL]


def test_every_control_has_an_accessible_name(qtbot: QtBot) -> None:
    window = QtAboutWindow()
    qtbot.addWidget(window)
    window.bind_presenter(AboutPresenter(window, _Opener(), _Notifier(), "0.1.0"))

    assert window.check_button.accessibleName() == "Check for updates"
    assert window.close_button.accessibleName() == "Close About"
