import re
from pathlib import Path

import pytest

from tools.release.version import REPOSITORY_ROOT

WORKFLOWS = sorted((REPOSITORY_ROOT / ".github" / "workflows").glob("*.yml"))
RELEASE_WORKFLOW = REPOSITORY_ROOT / ".github" / "workflows" / "release.yml"
PINNED_ACTION = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40}$")
USES_LINE = re.compile(r"^\s*-?\s*uses:\s*(?P<action>\S+)", re.MULTILINE)


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda path: path.name)
def test_every_action_is_pinned_to_a_commit(workflow: Path) -> None:
    actions = USES_LINE.findall(workflow.read_text(encoding="utf-8"))

    assert actions
    assert [action for action in actions if not PINNED_ACTION.match(action)] == []


def test_the_release_workflow_runs_on_version_tags_and_by_hand() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")

    assert 'tags: ["v*"]' in text
    assert "workflow_dispatch:" in text


def test_the_release_is_only_ever_created_as_a_draft() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")

    assert text.count("gh release create") == 1
    assert "--draft" in text
    assert "--verify-tag" in text


def test_only_the_release_job_may_write_to_the_repository() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    header, _, release_job = text.partition("\n  release:\n")

    assert "contents: write" not in header
    assert header.count("contents: read") == 1
    assert release_job.count("contents: write") == 1


def test_the_release_job_waits_for_the_gate() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    _, _, release_job = text.partition("\n  release:\n")

    assert "needs: gate" in release_job


def test_checkouts_do_not_keep_the_token() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")

    assert text.count("actions/checkout@") == text.count("persist-credentials: false")
