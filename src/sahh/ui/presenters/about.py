"""Qt-free presenters of the About window and the Report a bug action."""

from dataclasses import dataclass
from typing import Protocol

from sahh.core.links import GITHUB_UPDATES, ISSUES_NEW_URL, UpdateChannel, bug_report_url
from sahh.core.ports import Notifier, UrlOpener

PRODUCT_NAME = "Sahh"
ABOUT_TITLE = "About Sahh"
TAGLINE = "Repairs Arabic-script text offline, from the system tray."
UNKNOWN_VERSION = "unknown"
CHECK_FOR_UPDATES_TEXT = "Check for updates"
CLOSE_ABOUT_TEXT = "Close"
BROWSER_FAILED_TEMPLATE = "The browser did not open. Open {url} yourself."


@dataclass(frozen=True, slots=True)
class AboutViewModel:
    """Presentation state of the About window."""

    title: str
    product_name: str
    version_text: str
    tagline: str
    update_note: str
    check_for_updates_text: str
    close_text: str


class AboutView(Protocol):
    """Thin view of the About window."""

    def render_about(self, model: AboutViewModel) -> None:
        """Render ``model`` into the window's widgets."""
        ...

    def present(self) -> None:
        """Show the window and bring it to the front."""
        ...


def _open_or_notify(opener: UrlOpener, notifier: Notifier, url: str, shown_url: str) -> None:
    if not opener.open_url(url):
        notifier.notify(PRODUCT_NAME, BROWSER_FAILED_TEMPLATE.format(url=shown_url))


class AboutPresenter:
    """Shows the version and opens the update page of the copy's channel on request."""

    def __init__(
        self,
        view: AboutView,
        opener: UrlOpener,
        notifier: Notifier,
        version: str | None,
        updates: UpdateChannel = GITHUB_UPDATES,
    ) -> None:
        """Create a presenter for the About window.

        Args:
            view: The About window.
            opener: Opens the releases page in the default browser.
            notifier: Tells the user when the browser does not open.
            version: The installed version, or ``None`` if it cannot be read.
            updates: The GitHub releases for the installer, the Store for the Store copy.
        """
        self._updates = updates
        self._view = view
        self._opener = opener
        self._notifier = notifier
        self._version = version if version is not None else UNKNOWN_VERSION

    def open(self) -> None:
        """Render the window and bring it to the front."""
        self._view.render_about(
            AboutViewModel(
                title=ABOUT_TITLE,
                product_name=PRODUCT_NAME,
                version_text=f"Version {self._version}",
                tagline=TAGLINE,
                update_note=self._updates.note,
                check_for_updates_text=CHECK_FOR_UPDATES_TEXT,
                close_text=CLOSE_ABOUT_TEXT,
            )
        )
        self._view.present()

    def check_for_updates(self) -> None:
        """Open the update page of the copy's channel; the user compares versions there."""
        url = self._updates.url
        _open_or_notify(self._opener, self._notifier, url, url)


class BugReportPresenter:
    """Opens the bug form with the versions filled in."""

    def __init__(
        self,
        opener: UrlOpener,
        notifier: Notifier,
        version: str | None,
        windows_version: str,
    ) -> None:
        """Create the action.

        Args:
            opener: Opens the form in the default browser.
            notifier: Tells the user when the browser does not open.
            version: The installed version, or ``None`` if it cannot be read.
            windows_version: A description of the operating system version.
        """
        self._opener = opener
        self._notifier = notifier
        self._version = version if version is not None else UNKNOWN_VERSION
        self._windows_version = windows_version

    def open_form(self) -> None:
        """Open the bug form; logs and text are never attached."""
        url = bug_report_url(self._version, self._windows_version)
        _open_or_notify(self._opener, self._notifier, url, ISSUES_NEW_URL)
