"""Guards for layering rules that import contracts cannot express."""

import ast
import tomllib
from collections.abc import Iterator
from pathlib import Path

import pytest

PACKAGE_ROOT = Path(__file__).resolve().parents[2] / "src" / "sahh"
PACK_DATA_ROOT = PACKAGE_ROOT / "packs"
PYPROJECT = PACKAGE_ROOT.parents[1] / "pyproject.toml"
SHARED_FIXER_PACKAGES = frozenset({"common"})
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


def _imported_modules(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            yield node.module
            yield from (f"{node.module}.{alias.name}" for alias in node.names)


def _imported_roots(tree: ast.AST) -> Iterator[str]:
    for module in _imported_modules(tree):
        yield module.split(".")[0]


def _string_constants(tree: ast.AST) -> Iterator[str]:
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


def _has_platform_guard(tree: ast.AST) -> bool:
    return any(
        isinstance(node, ast.If)
        and isinstance(node.test, ast.Compare)
        and ast.unparse(node.test.left) == "sys.platform"
        for node in ast.walk(tree)
    )


def _defers_annotations(tree: ast.Module) -> bool:
    return any(
        isinstance(node, ast.ImportFrom)
        and node.module == "__future__"
        and any(alias.name == "annotations" for alias in node.names)
        for node in tree.body
    )


def _platform_guarded_files() -> list[Path]:
    return [
        path
        for path in _python_files()
        if _has_platform_guard(ast.parse(path.read_text(encoding="utf-8")))
    ]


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
    qt_network = {name for name in _imported_modules(tree) if name.startswith("PySide6.QtNetwork")}
    forbidden = imported | qt_network
    assert not forbidden, f"network modules {sorted(forbidden)} are forbidden"


def test_import_scan_detects_network_modules_in_every_import_form() -> None:
    source = (
        "import socket\n"
        "import os.path\n"
        "from urllib.request import urlopen\n"
        "from PySide6 import QtNetwork\n"
        "from . import local\n"
    )
    tree = ast.parse(source)
    assert set(_imported_roots(tree)) == {"socket", "os", "urllib", "PySide6"}
    assert "PySide6.QtNetwork" in set(_imported_modules(tree))


def test_string_scan_finds_literals_used_as_identifiers() -> None:
    source = 'PACK = "xx"\nvalue = lookup("yy")\n'
    assert set(_string_constants(ast.parse(source))) == {"xx", "yy"}


def test_platform_guarded_modules_exist() -> None:
    assert _platform_guarded_files()


@pytest.mark.parametrize("path", _platform_guarded_files(), ids=str)
def test_platform_guarded_modules_defer_annotations(path: Path) -> None:
    # Guarded code never runs on the other platforms' CI jobs, and its annotations may name
    # types that exist only in type stubs; evaluating them on import would fail on the target
    # platform alone.
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert _defers_annotations(tree), "add 'from __future__ import annotations'"


def test_platform_guard_scan_detects_sys_platform_comparisons() -> None:
    assert _has_platform_guard(ast.parse('import sys\nif sys.platform == "win32":\n    pass\n'))
    assert not _has_platform_guard(ast.parse("if DEBUG:\n    pass\n"))


def test_annotation_scan_requires_the_future_import() -> None:
    assert _defers_annotations(ast.parse("from __future__ import annotations\n"))
    assert not _defers_annotations(ast.parse("from __future__ import division\n"))


def _independent_fixer_modules() -> set[str]:
    config = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    contracts = config["tool"]["importlinter"]["contracts"]
    return {
        module
        for contract in contracts
        if contract["type"] == "independence"
        for module in contract["modules"]
        if module.startswith("sahh.fixers.")
    }


def test_every_fixer_plugin_is_independent_of_the_others() -> None:
    plugins = {
        f"sahh.fixers.{path.parent.name}"
        for path in (PACKAGE_ROOT / "fixers").glob("*/__init__.py")
        if path.parent.name not in SHARED_FIXER_PACKAGES
    }
    assert _independent_fixer_modules() == plugins
