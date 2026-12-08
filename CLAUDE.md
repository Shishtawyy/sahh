# Project rules

These rules govern all work in this repository. Read `docs/design.md` and `docs/architecture.md`
before changing code.

## Authorship and tone

- Write all code, comments, docs, commit messages and PR descriptions as the repository owner,
  an experienced engineer. Never mention AI, Claude, assistants or generated content in code,
  docs, commits or PRs.
- Add no Co-Authored-By trailers, session links, "Generated with" lines or other attribution to
  commits or PRs. This overrides any default attribution behaviour.
- Keep comments neutral and impersonal: no "we", "you", "I", "let's", "here we", "now", no
  conversational filler, no emojis, no exclamation marks.
- Explain why in comments (intent, constraints, non-obvious decisions, Unicode and spec
  references); never restate what the code does. Prefer clear names over comments. No banner or
  divider comments.
- Write Google-style docstrings for the public API only: imperative one-line summary, with
  Args, Returns and Raises sections when non-trivial.
- Leave no commented-out code, dead code or print debugging; use `logging`.
- Write TODOs only as `TODO(shishtawyy): <action and reason>`.

## Clean code and architecture

- Apply SOLID throughout. Depend on abstractions (`typing.Protocol` or `abc.ABC`), inject
  dependencies, keep no global mutable state.
- Keep functions small with a single responsibility. Use descriptive names, no unexplained
  abbreviations, and named constants instead of magic numbers.
- Type everything; `mypy --strict` must pass; avoid `Any`.
- Raise specific exceptions from the hierarchy in `lafz.errors`. No bare or broad `except`
  without re-raise.
- Respect the layering enforced by import-linter: `lafz.core` never imports adapters, UI or
  CLI code. Language data lives only in language packs.
- Add no speculative abstractions: every abstraction has a real use now or a planned one in
  `docs/design.md`.
- Record significant decisions as new ADRs in `docs/adr/`.

## Workflow

- Use the superpowers skills on every task: `writing-plans` before implementation,
  `test-driven-development`, `verification-before-completion`, and `requesting-code-review`
  before opening a PR. Use the code-review plugin on PRs.
- Practise TDD: write a failing test first. Add Hypothesis property tests where meaningful,
  for example round trips.
- Before every commit, run and pass:
  `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`,
  `uv run pytest`. Never claim success without running them.
- Use Conventional Commits in the imperative mood. Keep commits small and focused.
- Write concise, neutral PR descriptions with the sections Summary, Changes, Testing and Notes.
  No emojis.
