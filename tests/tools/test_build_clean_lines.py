import hashlib
from pathlib import Path

import pytest

from tools.benchmarks import build_clean_lines as builder
from tools.benchmarks.build_clean_lines import (
    SourceMismatchError,
    android_lines,
    chromium_lines,
    clean_lines,
    django_lines,
    firefox_lines,
    pud_lines,
    tree_digest,
)

SALAM = "\u0633\u0644\u0627\u0645"
KITAB = "\u0643\u062a\u0627\u0628"
FTL = (
    "# This Source Code Form is subject to the terms of the Mozilla Public License\n"
    f"greeting = {SALAM}\n"
    "    .title = Title\n"
    f"    .label = {KITAB} {{ $name }}\n"
    "items =\n"
    "    { $count ->\n"
    f"        [one] {KITAB}\n"
    f"       *[other] {SALAM}\n"
    "    }\n"
    f"long =\n    {SALAM}\n    {KITAB}\n"
)
PO = (
    '#: admin.py:1\nmsgid "Hello"\nmsgstr "' + SALAM + '"\n\n'
    'msgid ""\n"Two"\nmsgstr ""\n"' + KITAB + '\\n"\n"\\"' + SALAM + '\\""\n'
)
CONLLU = f"# sent_id = 1\n# text = {SALAM} {KITAB}.\n1\t{SALAM}\t_\n"
XTB = (
    '<?xml version="1.0" ?><translationbundle lang="ar">'
    f'<translation id="1">{SALAM} &amp; {KITAB}</translation>'
    f'<translation id="2">{SALAM} <ph name="NAME" /></translation>'
    f'<translation id="3">{{COUNT,plural, =1{{{KITAB}}}other{{{SALAM}}}}}</translation>'
    f'<translation id="4">{KITAB}\n{SALAM}</translation>'
    "</translationbundle>"
)


def test_firefox_values_attributes_variants_and_continuations_are_kept(tmp_path: Path) -> None:
    (tmp_path / "a.ftl").write_text(FTL, encoding="utf-8")
    assert firefox_lines(tmp_path) == [
        SALAM,
        "Title",
        f"{KITAB} {{ $name }}",
        KITAB,
        SALAM,
        SALAM,
        KITAB,
    ]


def test_django_translations_are_unescaped_and_split(tmp_path: Path) -> None:
    (tmp_path / "django.po").write_text(PO, encoding="utf-8")
    assert django_lines(tmp_path) == [SALAM, KITAB, f'"{SALAM}"']


def test_pud_sentences_come_from_the_text_comments(tmp_path: Path) -> None:
    path = tmp_path / "ar_pud-ud-test.conllu"
    path.write_text(CONLLU, encoding="utf-8")
    assert pud_lines(path) == [f"{SALAM} {KITAB}."]


def test_chromium_messages_without_placeholders_are_kept_verbatim(tmp_path: Path) -> None:
    path = tmp_path / "ui_strings_ar.xtb"
    path.write_text(XTB, encoding="utf-8")
    assert chromium_lines([path]) == [f"{SALAM} & {KITAB}", KITAB, SALAM]


ANDROID = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<resources xmlns:xliff="urn:oasis:names:tc:xliff:document:1.2">'
    f'<string name="a" msgid="1">"{SALAM} \\"{KITAB}\\""</string>'
    f'<string name="b" msgid="2">"<xliff:g id="N">%1$s</xliff:g> {SALAM}"</string>'
    f'<string name="c" msgid="3">"{KITAB} %d"</string>'
    f'<string name="d" msgid="4">"{KITAB}\\n{SALAM}\\\'s"</string>'
    f'<plurals name="e"><item quantity="one">"{SALAM}"</item></plurals>'
    "</resources>"
)


def test_android_strings_without_placeholders_are_unescaped(tmp_path: Path) -> None:
    path = tmp_path / "strings.xml"
    path.write_text(ANDROID, encoding="utf-8")
    assert android_lines([path]) == [f'{SALAM} "{KITAB}"', KITAB, f"{SALAM}'s"]


def test_clean_lines_keep_distinct_arabic_lines_in_order() -> None:
    assert clean_lines(["  ", "Title", f" {SALAM} ", KITAB, SALAM, "x 1"]) == [SALAM, KITAB]


def test_clean_lines_leave_out_excluded_lines() -> None:
    assert clean_lines([SALAM, KITAB], excluded={SALAM}) == [KITAB]


def test_tree_digest_covers_names_and_contents(tmp_path: Path) -> None:
    (tmp_path / "a.ftl").write_text("one", encoding="utf-8")
    first = tree_digest(tmp_path, tmp_path.glob("*"))
    (tmp_path / "a.ftl").write_text("two", encoding="utf-8")
    second = tree_digest(tmp_path, tmp_path.glob("*"))
    (tmp_path / "a.ftl").rename(tmp_path / "b.ftl")
    assert len({first, second, tree_digest(tmp_path, tmp_path.glob("*"))}) == 3


def test_a_changed_source_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    path = tmp_path / "ar_pud-ud-test.conllu"
    path.write_text(CONLLU, encoding="utf-8")
    monkeypatch.setitem(builder.SOURCE_DIGESTS, "pud", hashlib.sha256(b"other").hexdigest())
    with pytest.raises(SourceMismatchError, match="pud"):
        builder.verify("pud", hashlib.sha256(path.read_bytes()).hexdigest())
