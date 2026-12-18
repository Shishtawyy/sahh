from dataclasses import dataclass, field

from sahh.core.links import (
    GITHUB_UPDATES,
    RELEASES_URL,
    STORE_UPDATES,
    UpdateChannel,
    bug_report_url,
)
from sahh.ui.presenters.about import (
    ABOUT_TITLE,
    BROWSER_FAILED_TEMPLATE,
    CHECK_FOR_UPDATES_TEXT,
    AboutPresenter,
    AboutViewModel,
    BugReportPresenter,
)


@dataclass
class FakeUrlOpener:
    opened: list[str] = field(default_factory=list)
    succeeds: bool = True

    def open_url(self, url: str) -> bool:
        self.opened.append(url)
        return self.succeeds


@dataclass
class FakeNotifier:
    shown: list[tuple[str, str]] = field(default_factory=list)

    def notify(self, title: str, message: str) -> None:
        self.shown.append((title, message))


@dataclass
class FakeAboutView:
    rendered: list[AboutViewModel] = field(default_factory=list)
    presented: int = 0

    def render_about(self, model: AboutViewModel) -> None:
        self.rendered.append(model)

    def present(self) -> None:
        self.presented += 1


def _about(
    version: str | None = "0.1.0", succeeds: bool = True, updates: UpdateChannel = GITHUB_UPDATES
) -> tuple[AboutPresenter, FakeAboutView, FakeUrlOpener, FakeNotifier]:
    view, opener, notifier = FakeAboutView(), FakeUrlOpener(succeeds=succeeds), FakeNotifier()
    return AboutPresenter(view, opener, notifier, version, updates), view, opener, notifier


def test_open_renders_the_version_and_shows_the_window() -> None:
    presenter, view, _, _ = _about()

    presenter.open()

    assert view.presented == 1
    model = view.rendered[-1]
    assert model.title == ABOUT_TITLE
    assert model.version_text == "Version 0.1.0"
    assert model.check_for_updates_text == CHECK_FOR_UPDATES_TEXT


def test_an_unknown_version_is_said_plainly() -> None:
    presenter, view, _, _ = _about(version=None)

    presenter.open()

    assert view.rendered[-1].version_text == "Version unknown"


def test_the_about_text_says_nothing_is_sent_by_the_application() -> None:
    presenter, view, _, _ = _about()

    presenter.open()

    assert "no network" in view.rendered[-1].update_note.lower()


def test_check_for_updates_opens_the_releases_page_and_nothing_else() -> None:
    presenter, _, opener, notifier = _about()

    presenter.check_for_updates()

    assert opener.opened == [RELEASES_URL]
    assert notifier.shown == []


def test_the_store_copy_opens_its_store_page_and_says_updates_come_from_the_store() -> None:
    presenter, view, opener, _ = _about(updates=STORE_UPDATES)

    presenter.open()
    presenter.check_for_updates()

    assert opener.opened == [STORE_UPDATES.url]
    assert view.rendered[-1].update_note == STORE_UPDATES.note


def test_a_browser_that_does_not_open_is_reported_with_the_address() -> None:
    presenter, _, _, notifier = _about(succeeds=False)

    presenter.check_for_updates()

    assert notifier.shown == [("Sahh", BROWSER_FAILED_TEMPLATE.format(url=RELEASES_URL))]


def test_report_a_bug_opens_the_form_with_both_versions() -> None:
    opener, notifier = FakeUrlOpener(), FakeNotifier()

    BugReportPresenter(opener, notifier, "0.1.0", "Windows-11-10.0.22631-SP0").open_form()

    assert opener.opened == [bug_report_url("0.1.0", "Windows-11-10.0.22631-SP0")]
    assert notifier.shown == []


def test_report_a_bug_without_a_known_version_says_unknown() -> None:
    opener = FakeUrlOpener()

    BugReportPresenter(opener, FakeNotifier(), None, "Windows").open_form()

    assert opener.opened == [bug_report_url("unknown", "Windows")]


def test_report_a_bug_reports_a_browser_that_does_not_open() -> None:
    opener, notifier = FakeUrlOpener(succeeds=False), FakeNotifier()

    BugReportPresenter(opener, notifier, "0.1.0", "Windows").open_form()

    assert len(notifier.shown) == 1
    assert "github.com/Shishtawyy/sahh/issues" in notifier.shown[0][1]
