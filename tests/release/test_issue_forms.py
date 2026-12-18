import re
from pathlib import Path

from sahh.core.links import BUG_REPORT_TEMPLATE, VERSION_FIELD, WINDOWS_FIELD
from sahh.ui.logging_setup import LOG_FILENAME
from tools.release.version import REPOSITORY_ROOT

TEMPLATES = REPOSITORY_ROOT / ".github" / "ISSUE_TEMPLATE"
BODY_ITEM = re.compile(r"^  - type: ", re.MULTILINE)
FIELD_ID = re.compile(r"^    id: (\w+)$", re.MULTILINE)


def _read(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


def _items(text: str) -> dict[str, str]:
    """Map each body item's id to its text; markdown items have no id and are skipped."""
    parts = BODY_ITEM.split(text.partition("\nbody:\n")[2])
    found: dict[str, str] = {}
    for part in parts:
        match = FIELD_ID.search(part)
        if match is not None:
            found[match.group(1)] = part
    return found


def _required(item: str) -> bool:
    return "required: true" in item


def test_blank_issues_are_disabled() -> None:
    assert "blank_issues_enabled: false" in _read("config.yml")


def test_security_reports_are_pointed_to_the_private_channel() -> None:
    assert "/security/advisories/new" in _read("config.yml")


def test_the_url_parameters_of_the_tray_action_name_fields_of_the_bug_form() -> None:
    assert (TEMPLATES / BUG_REPORT_TEMPLATE).is_file()
    items = _items(_read(BUG_REPORT_TEMPLATE))

    assert VERSION_FIELD in items
    assert WINDOWS_FIELD in items


def test_the_bug_form_asks_for_everything_a_report_needs() -> None:
    items = _items(_read(BUG_REPORT_TEMPLATE))

    assert {"version", "windows", "layouts", "steps", "expected", "actual", "log"} <= set(items)
    for field in ("version", "windows", "layouts", "steps", "expected", "actual"):
        assert _required(items[field]), field


def test_the_log_is_optional_and_its_path_and_content_are_stated() -> None:
    log = _items(_read(BUG_REPORT_TEMPLATE))["log"]

    assert not _required(log)
    assert f"%LOCALAPPDATA%\\Sahh\\{LOG_FILENAME}" in log
    assert "never" in log.lower()
    assert "text" in log.lower()


def test_the_bug_form_never_asks_for_the_text_itself() -> None:
    text = _read(BUG_REPORT_TEMPLATE).lower()

    assert "do not paste private text" in text


def test_the_feature_form_asks_for_the_need_and_the_idea() -> None:
    items = _items(_read("feature_request.yml"))

    assert {"problem", "proposal"} <= set(items)
    assert _required(items["problem"])


def test_both_forms_have_the_fields_github_requires() -> None:
    for name in (BUG_REPORT_TEMPLATE, "feature_request.yml"):
        text = _read(name)
        assert re.search(r"^name: .+$", text, re.MULTILINE), name
        assert re.search(r"^description: .+$", text, re.MULTILINE), name
