---
name: gate
description: Use before every commit and before reporting work as done: runs the full check gate (ruff, format, mypy, import-linter, codespell, pytest) and reports every result.
---

1. Run each command from the repository root and stop at the first failure:
   - `uv run ruff check .`
   - `uv run ruff format --check .`
   - `uv run mypy`
   - `uv run lint-imports`
   - `uv run codespell`
   - `uv run pytest`
2. On a failure, show the failing output, fix the cause with a test first where it is a behaviour
   change, and run the whole gate again from the first command.
3. Report the final result of every command, including the pytest summary line. Never report the
   gate as passing without having run it in this conversation.
