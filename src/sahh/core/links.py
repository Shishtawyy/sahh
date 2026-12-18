"""Addresses the application opens in the user's browser; it never requests them itself."""

REPOSITORY_URL = "https://github.com/Shishtawyy/sahh"
RELEASES_URL = f"{REPOSITORY_URL}/releases"
ISSUES_NEW_URL = f"{REPOSITORY_URL}/issues/new"
# The issue form in .github/ISSUE_TEMPLATE; the field ids below must match its `id` entries.
BUG_REPORT_TEMPLATE = "bug_report.yml"
VERSION_FIELD = "version"
WINDOWS_FIELD = "windows"

# RFC 3986 section 2.3: letters, digits and "-._~" need no encoding.
_UNRESERVED = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_TEXT_ENCODING = "utf-8"


def percent_encode(text: str) -> str:
    """Encode ``text`` for a URL query component.

    ``urllib`` is not imported anywhere in the package (docs/adr/0007), so the encoding is done
    here; every byte of the UTF-8 form outside the unreserved set becomes ``%XX``.
    """
    return "".join(
        chr(byte) if byte in _UNRESERVED else f"%{byte:02X}" for byte in text.encode(_TEXT_ENCODING)
    )


def bug_report_url(version: str, windows_version: str) -> str:
    """Return the address of the bug form with the version fields filled in.

    The form is only opened; nothing is sent until the user submits it on the site.
    """
    fields = (
        ("template", BUG_REPORT_TEMPLATE),
        (VERSION_FIELD, version),
        (WINDOWS_FIELD, windows_version),
    )
    query = "&".join(f"{name}={percent_encode(value)}" for name, value in fields)
    return f"{ISSUES_NEW_URL}?{query}"
