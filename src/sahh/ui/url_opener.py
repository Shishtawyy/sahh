"""Opens addresses in the user's default browser through the desktop."""

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices


class QtUrlOpener:
    """``UrlOpener`` over ``QDesktopServices``.

    The desktop starts the browser; Sahh itself opens no connection.
    """

    def open_url(self, url: str) -> bool:
        """Open ``url`` in the default browser; return whether the desktop accepted it."""
        return QDesktopServices.openUrl(QUrl(url))
