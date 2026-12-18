from urllib.parse import parse_qs, quote, urlsplit

from hypothesis import given
from hypothesis import strategies as st

from sahh.core.links import (
    BUG_REPORT_TEMPLATE,
    GITHUB_UPDATES,
    ISSUES_NEW_URL,
    RELEASES_URL,
    REPOSITORY_URL,
    STORE_PRODUCT_ID,
    STORE_UPDATES,
    bug_report_url,
    percent_encode,
)


def test_the_releases_page_belongs_to_the_repository() -> None:
    assert f"{REPOSITORY_URL}/releases" == RELEASES_URL
    assert REPOSITORY_URL == "https://github.com/Shishtawyy/sahh"


def test_unreserved_characters_are_left_alone() -> None:
    assert percent_encode("Aa09-._~") == "Aa09-._~"


def test_reserved_and_non_ascii_characters_are_encoded_as_utf8_bytes() -> None:
    assert percent_encode("a b&c=d") == "a%20b%26c%3Dd"
    assert percent_encode("\u0630") == "%D8%B0"


@given(st.text())
def test_encoding_agrees_with_the_standard_library(text: str) -> None:
    assert percent_encode(text) == quote(text, safe="")


def test_the_bug_report_url_opens_the_bug_form_with_both_fields_filled() -> None:
    url = bug_report_url("0.1.0", "Windows-11-10.0.22631-SP0")

    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == ISSUES_NEW_URL
    assert parse_qs(parts.query) == {
        "template": [BUG_REPORT_TEMPLATE],
        "version": ["0.1.0"],
        "windows": ["Windows-11-10.0.22631-SP0"],
    }


@given(st.text(), st.text())
def test_any_version_text_reads_back_unchanged(version: str, windows: str) -> None:
    query = parse_qs(urlsplit(bug_report_url(version, windows)).query, keep_blank_values=True)

    assert query["version"] == [version]
    assert query["windows"] == [windows]


def test_the_store_update_channel_opens_the_store_page_of_the_reserved_product() -> None:
    assert STORE_UPDATES.url == f"ms-windows-store://pdp/?productid={STORE_PRODUCT_ID}"
    assert STORE_PRODUCT_ID == "9NZ1MNM1587S"
    assert "Microsoft Store" in STORE_UPDATES.note


def test_the_github_update_channel_opens_the_releases_page() -> None:
    assert GITHUB_UPDATES.url == RELEASES_URL
    assert "no network" in GITHUB_UPDATES.note.lower()
