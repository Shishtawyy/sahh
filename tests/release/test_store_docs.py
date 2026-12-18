"""The Store documents state the facts the package and the code fix."""

from pathlib import Path

from tools.release.msix import IDENTITY_NAME, STORE_ID, package_family_name
from tools.release.version import REPOSITORY_ROOT

README = REPOSITORY_ROOT / "README.md"
PRIVACY = REPOSITORY_ROOT / "PRIVACY.md"
LISTING = REPOSITORY_ROOT / "docs" / "store" / "listing.md"
PUBLISHING = REPOSITORY_ROOT / "docs" / "store" / "publishing.md"
BUG_FORM = REPOSITORY_ROOT / ".github" / "ISSUE_TEMPLATE" / "bug_report.yml"
PACKAGED_LOG = (
    rf"%LOCALAPPDATA%\Packages\{package_family_name()}\LocalCache\Local\Sahh\sahh-tray.log"
)
INSTALLED_LOG = r"%LOCALAPPDATA%\Sahh\sahh-tray.log"


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_the_readme_and_the_bug_form_give_both_log_locations() -> None:
    for path in (README, BUG_FORM):
        text = _text(path)
        assert PACKAGED_LOG in text, path.name
        assert INSTALLED_LOG in text, path.name


def test_the_readme_links_the_privacy_policy() -> None:
    assert "](PRIVACY.md)" in _text(README)


def test_the_privacy_policy_states_what_the_store_asks() -> None:
    text = _text(PRIVACY)

    for fact in (
        "no network code",
        "docs/adr/0007",
        "docs/adr/0006",
        "clipboard",
        "in memory",
        "never",
        "on your device",
        "About",
        "Report a bug",
    ):
        assert fact in text, fact


def test_the_listing_has_both_languages_and_the_arabic_name() -> None:
    text = _text(LISTING)

    assert "Sahh - صح" in text
    for heading in (
        "Short description",
        "Description",
        "Features",
        "Search terms",
        "What's new in this version",
        "Screenshots",
    ):
        assert text.count(f"### {heading}") == 2, heading


def test_the_publishing_steps_name_the_reserved_package() -> None:
    text = _text(PUBLISHING)

    assert IDENTITY_NAME in text
    assert STORE_ID in text
    assert "PRIVACY.md" in text
    assert "docs/store/listing.md" in text
