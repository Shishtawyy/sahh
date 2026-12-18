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


def test_the_release_carries_the_installer_and_its_checksum_and_no_archive() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    create = text.partition("gh release create")[2]

    assert '"dist/release/$INSTALLER_NAME"' in create
    assert "dist/release/SHA256SUMS.txt" in create
    assert ".zip" not in text
    assert "Expand-Archive" not in text


def test_inno_setup_is_pinned_to_one_version_and_checked_after_the_install() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")

    assert re.search(r'^\s+INNO_SETUP_VERSION: "\d+\.\d+\.\d+"$', text, re.MULTILINE)
    assert "choco install innosetup --version $env:INNO_SETUP_VERSION" in text
    # The installed version is read before the install, when it is skipped, and again after it.
    assert text.count("Get-InnoSetup") >= 3
    assert text.count("$inno.Version -ne $env:INNO_SETUP_VERSION") >= 2


def test_the_installer_is_installed_tested_and_uninstalled_before_the_draft_is_created() -> None:
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    steps = [
        text.index("-Action Install"),
        text.index("tests/release/test_frozen_build.py"),
        text.index("-Action Uninstall"),
        text.index("gh release create"),
    ]

    assert steps == sorted(steps)
    assert "SAHH_FROZEN_DIST = Join-Path $env:LOCALAPPDATA 'Programs\\Sahh'" in text


def test_the_smoke_test_and_the_installer_script_agree_on_the_application_id() -> None:
    script = (REPOSITORY_ROOT / "release" / "windows" / "sahh.iss").read_text(encoding="utf-8")
    smoke = (REPOSITORY_ROOT / "release" / "windows" / "smoke-test-installer.ps1").read_text(
        encoding="utf-8"
    )
    inno = re.search(r"^AppId=\{\{([0-9A-F-]{36})\}$", script, re.MULTILINE)
    powershell = re.search(r"^\$AppId = '([0-9A-F-]{36})'$", smoke, re.MULTILINE)

    assert inno is not None
    assert powershell is not None
    assert inno.group(1) == powershell.group(1)


def test_derived_names_carry_no_carriage_return_from_the_windows_console() -> None:
    # Python writes CRLF on Windows; a stray carriage return would end up in the file names.
    text = RELEASE_WORKFLOW.read_text(encoding="utf-8")
    derived = re.findall(r'echo "(?:VERSION|FILE_VERSION|INSTALLER_NAME)=.*"', text)
    assert len(derived) == 3
    assert all("tr -d '\\r'" in line for line in derived)
