# 0004. Language support through data-driven language packs

Status: Accepted

## Context

v1 targets Arabic, but the same three problems affect Persian, Urdu and other languages
written in Arabic script, and the wrong-layout problem affects any pair of layouts. Hardcoding
Arabic letters, layouts or language codes in the core would make every new language a code
change and a review of core logic.

## Decision

- The core models concepts only: script, language pack, keyboard layout, physical key,
  detection hints. It contains no letters, layouts or language codes.
- Each script and language is described by TOML data files in a pack root with `scripts/`
  and `languages/` directories. Packs are discovered through the `lafz.language_packs` entry
  point group and explicit directories, and are validated on load. Invalid packs are skipped
  with a logged reason.
- Fixers are generic strategies configured by a pack. A factory declares the capabilities it
  requires; the registry pairs factories with compatible packs.
- Architecture tests reject non-ASCII text and pack identifiers in the core and fixer code.

## Consequences

- Adding a language requires data files and tests, with no core changes.
- Algorithms must be expressed in terms of Unicode properties and pack data, which constrains
  some language-specific heuristics to optional, pack-selected components.
- Pack files need schema validation and clear error reporting.
