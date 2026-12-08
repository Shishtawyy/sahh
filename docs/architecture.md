# Architecture

This document describes the code as it stands and how to extend it. The product scope and the
planned layers are in [`design.md`](design.md); decisions are recorded in [`adr/`](adr/).

## Layers

```
lafz.cli            command-line interface
lafz.bootstrap      composition root: discovers language packs and fixer plugins
lafz.fixers.*       fixer plugins (code, no language data)
lafz.packs          built-in language packs (TOML data only)
lafz.core           models, protocols, registries and the confidence gate
```

Dependencies point inwards:

- `lafz.core` imports none of the other layers and has no OS, UI or network code.
- `lafz.fixers` imports only `lafz.core` and third-party libraries.
- `lafz.cli` reaches plugins and packs only through `lafz.bootstrap`.
- No module imports a network library.

import-linter enforces these rules (`uv run lint-imports`, configured in `pyproject.toml`).
The tests in `tests/architecture/` add the rules that import contracts cannot express:
`lafz.core`, `lafz.fixers` and `lafz.cli` contain only ASCII source and never name a language
pack, so that language data stays in packs.

The tray application adds `lafz.ui` and `lafz.adapters.*` in later milestones, behind ports
defined in `lafz.core`.

## Core

| Module | Responsibility |
|---|---|
| `detection` | `Detection`: a confidence in `[0, 1]` and a human-readable reason |
| `script` | `Script`: letter and presentation-form ranges, direction and mirrored pairs |
| `language_pack` | `LanguagePack`: identifier, names, script and capabilities |
| `pack_loader` | Strict TOML loading of scripts and packs; raises `PackValidationError` |
| `pack_registry` | Discovers pack roots from entry points and directories; skips invalid data |
| `fixer` | `Fixer` and `FixerFactory` protocols |
| `fixer_registry` | Discovers fixer factories from entry points and creates fixers for packs |
| `policy` | `apply_if_confident`: the confidence gate in front of every fix |

Registries never fail on a broken plugin or pack. They log a warning and record a `Rejection`,
so one bad installation cannot disable the others.

## Adding a fixer

A fixer repairs one kind of defect. It is pure, total and deterministic: `fix` never raises
and returns its input unchanged when there is no evidence of the defect.

1. Create a package under `src/lafz/fixers/<fixer_id>/`, or in a separate distribution.
2. Implement the `Fixer` protocol: `fixer_id`, `detect(text) -> Detection` and
   `fix(text) -> str`. Read every script- or language-specific value from the `LanguagePack`
   passed to the factory, never from constants in the code.
3. Implement the `FixerFactory` protocol: `fixer_id`, `required_capabilities` and
   `create(pack) -> Fixer`. A factory is offered only packs that declare all of its required
   capabilities.
4. Register the factory class in `pyproject.toml`:

   ```toml
   [project.entry-points."lafz.fixers"]
   my_fixer = "lafz.fixers.my_fixer:MyFixerFactory"
   ```

5. Write tests first, under `tests/fixers/`: unit tests for each step, Hypothesis properties
   where an inverse exists (for example `fix(break(text)) == text`), totality on arbitrary
   strings, and fixtures of real inputs with expected outputs.
6. Add the capability to the packs that supply the data the fixer needs.

`lafz.fixers.baked_repair` is the reference implementation. ADR 0008 explains its pipeline.

## Adding a language pack

A language pack is data only. A pack root holds scripts and languages:

```
my-packs/
  scripts/
    arab.toml
  languages/
    fa/
      pack.toml
```

A script file describes a writing system shared by several languages:

```toml
schema_version = 1
id = "Arab"                       # ISO 15924 code
direction = "rtl"                 # "rtl" or "ltr"
letter_ranges = ["0600-06FF"]     # hexadecimal, inclusive
presentation_form_ranges = ["FB50-FDFF", "FE70-FEFF"]
word_ligature_ranges = ["FDF0-FDFB"]  # whole-word forms also typed on purpose; may be empty
mirrored_pairs = [["(", ")"]]
```

A language file names its script and the capabilities its data supports:

```toml
schema_version = 1
id = "fa"                         # BCP 47 language tag
script = "Arab"                   # a script id from any pack root
capabilities = ["baked_repair"]  # add "lexical_order" only if arafix covers the language

[names]
en = "Persian"
fa = "فارسی"
```

Unknown or missing keys, wrong types and malformed ranges reject the file with a message that
names it. A language may use a script defined in another root, including the built-in one.

To ship a pack:

- **Built in:** add the files under `src/lafz/packs/` and tests under `tests/packs/`.
- **As a distribution:** publish a package containing a `scripts/` or `languages/` directory and
  register it under the `lafz.language_packs` entry point group.
- **Locally:** keep the files in a directory and pass it with `--packs-dir`. Later sources
  override earlier ones, with a warning, when identifiers collide.

Check a pack directory with `lafz packs validate DIR`. It exits with status 1 when DIR is not a
directory, holds no pack data, or contains a file that fails to load, and prints each problem.

Capabilities used by the built-in fixer:

| Capability | Meaning |
|---|---|
| `baked_repair` | The script data supports repair of baked text. |
| `lexical_order` | arafix's lexicon covers the language, so it may supply order evidence. |
