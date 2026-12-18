# Contributing to Sahh

Contributions of every size are welcome: bug reports, samples of broken text from real
applications, language packs, fixes and documentation.

## Reporting a problem

Open an issue with the command you ran, the input (attach the file rather than pasting it, so
the exact code points survive), the output you expected and the output you got. For text from a
PDF, name the application that produced the PDF and the one it was copied from. Report
security problems privately as described in [`SECURITY.md`](SECURITY.md).

## Development setup

Requirements: Python 3.11 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/Shishtawyy/sahh.git
cd sahh
uv sync
uv run pre-commit install
```

## How the code is written

How the project is built is described in the README under
[How Sahh is built](README.md#how-sahh-is-built). Code is written under the rules in
[`AGENTS.md`](AGENTS.md), which apply to every contribution, whoever or whatever writes it.

## Before opening a pull request

Read [`docs/design.md`](docs/design.md) and [`docs/architecture.md`](docs/architecture.md)
first. The layering is enforced: `sahh.core` never imports fixers, packs, adapters or entry
points, fixers depend only on the core, and language data lives only in language packs.

- Write a failing test first, then the change that makes it pass. Add Hypothesis property tests
  where a property exists, such as a round trip.
- Keep everything typed; `mypy --strict` must pass.
- Raise exceptions from the hierarchy in `sahh.errors`.
- Record significant decisions as a new ADR in [`docs/adr/`](docs/adr/).

Run the same checks as CI. All must pass:

```bash
uv run ruff check .
```

```bash
uv run ruff format --check .
```

```bash
uv run mypy
```

```bash
uv run lint-imports
```

```bash
uv run codespell
```

```bash
uv run pytest
```

```bash
uv run coverage report --include="*/sahh/core/*" --fail-under=90
```

## Commits and pull requests

- Use [Conventional Commits](https://www.conventionalcommits.org/) in the imperative mood, for
  example `fix(preshape): keep combining marks on wrapped lines`.
- Keep commits small and focused on one change.
- Describe a pull request under the headings Summary, Changes, Testing and Notes.

## Building the Windows application

The release build uses PyInstaller and Inno Setup 6.7.1. PyInstaller comes from the `release`
dependency group; install Inno Setup from [jrsoftware.org](https://jrsoftware.org/isdl.php) or with
`choco install innosetup --version 6.7.1`. Build on Windows:

```bash
uv sync --group release
```

```bash
uv run pyinstaller --noconfirm --clean release/windows/sahh.spec
```

The folder `dist/sahh` holds `sahh-tray` and `sahh`. Point the frozen-build tests at it:

```bash
SAHH_FROZEN_DIST=dist/sahh uv run pytest tests/release/test_frozen_build.py --no-cov
```

To build the installer, compile `release/windows/sahh.iss` with the version, the file version and
the folder:

```bash
ISCC.exe /DAppVersion=0.1.0 /DAppFileVersion=0.1.0.0 /DSourceDir=dist\sahh /DOutputDir=dist\release release\windows\sahh.iss
```

The result is `dist/release/Sahh-0.1.0-setup.exe`. The version comes from `pyproject.toml` only;
`python -m tools.release version`, `file-version` and `installer-name` print the values the
workflow passes. A release is a tag `vX.Y.Z` that matches it; the release workflow builds the
installer, tests a silent install and uninstall, and drafts the release, and the owner publishes
it by hand ([ADR 0022](docs/adr/0022-windows-release-packaging.md),
[ADR 0023](docs/adr/0023-installer-startup-and-links-without-network-code.md)).

The Microsoft Store package is packed from the same build with MakePri and MakeAppx from the
Windows SDK (10.0.26100.0 in the release workflow). Lay out the package folder, index its logos
into `resources.pri`, then pack it:

```bash
uv run python -m tools.release msix-layout --source dist/sahh --output dist/msix-layout
```

```bash
uv run python -m tools.release msix-resource-sources --layout dist/msix-layout --output dist/msix-resources
```

```bash
makepri.exe createconfig /cf dist\msix-priconfig.xml /dq en-US /pv 10.0.0 /o
```

```bash
makepri.exe new /pr dist\msix-resources /cf dist\msix-priconfig.xml /mn dist\msix-resources\AppxManifest.xml /of dist\msix-layout\resources.pri /o
```

```bash
makeappx.exe pack /d dist\msix-layout /p dist\msix\Sahh-0.1.0.msix /o
```

The package is unsigned; the Store signs it. To run it locally, turn on developer mode and
register the folder with `Add-AppxPackage -Register dist\msix-layout\AppxManifest.xml`. After a
change to the brand sources, regenerate its logos with `uv run python -m tools.brand.msix`
([ADR 0025](docs/adr/0025-microsoft-store-msix-package.md),
[publishing steps](docs/store/publishing.md)).

## Language packs

A language is added with data files and tests only. The procedure is in
[`docs/adding-a-language.md`](docs/adding-a-language.md); check a pack directory with
`uv run sahh packs validate path/to/packs`.

## Fixtures and generated files

- PDF extraction fixtures under `tests/fixtures/baked/` and `tests/fixtures/documents/` are
  generated by `tools/fixtures/build_baked_fixtures.py` and
  `tools/fixtures/build_document_fixtures.py`; do not edit them by hand. The document fixtures
  keep each extractor's output unedited, and every line the repair does not restore names an
  entry of the known limitations in
  [ADR 0008](docs/adr/0008-baked-text-repair-pipeline.md#known-limitations).
- Brand exports, the wordmark and the README demo image are generated by the scripts in
  `tools/brand/`; [`docs/brand.md`](docs/brand.md) lists the commands. Regenerate the demo
  image after a change that alters the repair output.

## License

Contributions are accepted under the [MIT License](LICENSE) that covers the project.
