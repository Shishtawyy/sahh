from pathlib import Path

NOTES = Path(__file__).resolve().parents[2] / "release" / "windows" / "release-notes.md"


def test_the_notes_hold_no_placeholder_the_workflow_leaves_unfilled() -> None:
    text = NOTES.read_text(encoding="utf-8")

    assert "<version>" not in text
    assert "{version}" not in text
