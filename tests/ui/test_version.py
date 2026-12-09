from importlib import metadata

import pytest

from sahh.version import format_version_label, installed_version


def test_installed_version_reads_distribution_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(metadata, "version", lambda name: f"9.9.9-{name}")
    assert installed_version() == "9.9.9-sahh"


def test_installed_version_returns_none_when_metadata_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    assert installed_version() is None


def test_format_version_label_includes_version_when_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(metadata, "version", lambda _name: "1.2.3")
    assert format_version_label("Sahh") == "Sahh 1.2.3"


def test_format_version_label_falls_back_when_metadata_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing(name: str) -> str:
        raise metadata.PackageNotFoundError(name)

    monkeypatch.setattr(metadata, "version", missing)
    assert format_version_label("Sahh") == "Sahh (version unknown)"
