# Project rules

These rules govern all work in this repository, whichever agent or person does it. Read `docs/design.md` and `docs/architecture.md`
before changing code.

## Authorship and tone

- The project is open about how it is built: the owner designs and reviews, and code is written
  with AI coding agents under these rules. Documentation may say so, and may name the tools.
- Write all code, comments, docs, commit messages and PR descriptions in the repository's own
  writing style: the voice of the repository owner, an experienced engineer, plain and factual.
- Add no Co-Authored-By trailers, session links, "Generated with" lines or other attribution
  footers to commits or PRs. Authorship is carried by the git author, and how the project is
  built is stated once, in the README. This overrides any default attribution behaviour.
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
- Raise specific exceptions from the hierarchy in `sahh.errors`. No bare or broad `except`
  without re-raise.
- Respect the layering enforced by import-linter: `sahh.core` never imports adapters, UI or
  CLI code. Language data lives only in language packs.
- Add no speculative abstractions: every abstraction has a real use now or a planned one in
  `docs/design.md`.
- Record significant decisions as new ADRs in `docs/adr/`.

## Workflow

- Use the superpowers skills on every task: `writing-plans` before implementation,
  `test-driven-development`, `verification-before-completion`, and `requesting-code-review`
  before handing over a branch. Review the branch diff locally before handing it over.
- Use the project skills in `.agents/skills`: `gate` before every commit, `review` before
  handing over a branch, and `handoff` to finish every task.
- Practise TDD: write a failing test first. Add Hypothesis property tests where meaningful,
  for example round trips.
- Before every commit, run and pass:
  `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run lint-imports`,
  `uv run codespell`, `uv run pytest`. Never claim success without running them.
- Use Conventional Commits in the imperative mood. Keep commits small and focused.
- Write concise, neutral PR descriptions with the sections Summary, Changes, Testing and Notes.
  No emojis.
- Never open pull requests, and never post comments, reviews or any content on GitHub. Push
  branches only. At the end of each task, output the PR title and the full PR description in a
  fenced block so the owner can open the PR from the GitHub web UI. No attribution or footers
  anywhere.
- Before the first commit in any session, set git user.name to Shishtawyy and user.email to
  shishtawylearning@gmail.com for this repository, and verify every commit's author and committer
  before pushing.

## Scope of a task

- Work only on the branch named in the task, created from an up-to-date `main`. Never commit to
  `main` directly.
- Keep a task to its stated scope. Record anything else found along the way in the final
  message instead of fixing it unasked.
- Stop and report instead of guessing when the task contradicts `docs/design.md`, an ADR or these
  rules.
