"""Guards for layering rules that import contracts cannot express."""

import ast
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "src" / "lafz"
PACK_DATA_ROOT = PACKAGE_ROOT / "packs"
LANGUAGE_NEUTRAL_PACKAGES = ("core", "fixers", "adapters", "cli")
NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "ftplib",
        "http",
        "httpx",
        "imaplib",
        "poplib",
        "requests",
        "smtplib",
        "socket",
        "socketserver",
        "ssl",
        "urllib",
        "urllib3",
        "websocket",
        "websockets",
        "xmlrpc",
    }
)
ASCII_LIMIT = 0x7F


def _python_files(*packages: str) -> list[Path]:
    roots = [PACKAGE_ROOT / package for package in packages] if packages else [PACKAGE_ROOT]
    return sorted(path for root in roots for path in root.rglob("*.py"))


def _imported_roots(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module.split(".")[0]


def _string_constants(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def _pack_identifiers() -> set[str]:
    identifiers: set[str] = set()
    for data_file in PACK_DATA_ROOT.rglob("*.toml"):
        document = tomllib.loads(data_file.read_text(encoding="utf-8"))
        identifier = document.get("id")
        if isinstance(identifier, str):
            identifiers.add(identifier)
    return identifiers


def test_language_neutral_packages_exist() -> None:
    for package in LANGUAGE_NEUTRAL_PACKAGES:
        assert (PACKAGE_ROOT / package / "__init__.py").is_file(), package


def test_built_in_packs_declare_identifiers() -> None:
    assert _pack_identifiers()


@pytest.mark.parametrize("path", _python_files(*LANGUAGE_NEUTRAL_PACKAGES), ids=str)
def test_language_neutral_code_is_ascii_only(path: Path) -> None:
    offending = sorted(
        {char for char in path.read_text(encoding="utf-8") if ord(char) > ASCII_LIMIT}
    )
    assert not offending, f"non-ASCII characters {offending} belong in a language pack"


@pytest.mark.parametrize("path", _python_files(*LANGUAGE_NEUTRAL_PACKAGES), ids=str)
def test_language_neutral_code_names_no_pack(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    leaked = _pack_identifiers().intersection(_string_constants(tree))
    assert not leaked, f"pack identifiers {sorted(leaked)} are hardcoded"


@pytest.mark.parametrize("path", _python_files(), ids=str)
def test_no_network_modules_are_imported(path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imported = NETWORK_MODULES.intersection(_imported_roots(tree))
    assert not imported, f"network modules {sorted(imported)} are forbidden"


def test_import_scan_detects_network_modules_in_every_import_form() -> None:
    source = (
        "import socket\nimport os.path\nfrom urllib.request import urlopen\nfrom . import local\n"
    )
    assert set(_imported_roots(ast.parse(source))) == {"socket", "os", "urllib"}


def test_string_scan_finds_literals_used_as_identifiers() -> None:
    source = 'PACK = "xx"\nvalue = lookup("yy")\n'
    assert set(_string_constants(ast.parse(source))) == {"xx", "yy"}
