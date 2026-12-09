import re
import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pytest

from sahh.core.fixer import Fixer
from sahh.core.language_pack import LanguagePack
from sahh.fixers.baked_repair import BakedRepairFactory
from sahh.fixers.preshape import PreshapeFactory, ShapingMode

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "tests" / "fixtures" / "documents"
LIMITATIONS_ADR = ROOT / "docs" / "adr" / "0008-baked-text-repair-pipeline.md"
FORMAT_CATEGORY = "Cf"
REASON_SEPARATOR = "; "
MANIFEST = tomllib.loads((CORPUS / "manifest.toml").read_text(encoding="utf-8"))
SOURCES = (CORPUS / "source.txt").read_text(encoding="utf-8").splitlines()


@dataclass(frozen=True)
class DocumentLine:
    case: str
    number: int
    extracted: str
    expected: str
    comparison: str


def _extracted_lines(case: str) -> list[str]:
    # Extractors pad lines with trailing spaces and blank lines between paragraphs; neither is
    # part of the sentence, while leading spaces are kept because they can be damage.
    text = (CORPUS / f"{case}.txt").read_text(encoding="utf-8")
    return [line.rstrip() for line in text.splitlines() if line.strip()]


def _line_cases() -> list[object]:
    params: list[object] = []
    for case in MANIFEST["case"]:
        lines = _extracted_lines(case["name"])
        if "split_reason" in case:
            # Lines of a split extraction that hold one whole sentence, numbered as extracted.
            pairs = [
                (int(number), int(sentence)) for number, sentence in case["whole_lines"].items()
            ]
        else:
            pairs = [(number, number) for number in range(1, len(SOURCES) + 1)]
            assert len(lines) == len(SOURCES)
        for number, sentence in pairs:
            reason = case["limitations"].get(str(number))
            marks = [pytest.mark.xfail(reason=reason, strict=True)] if reason else []
            document_line = DocumentLine(
                case["name"], number, lines[number - 1], SOURCES[sentence - 1], case["comparison"]
            )
            params.append(pytest.param(document_line, marks=marks, id=f"{case['name']}:{number}"))
    return params


def _split_cases() -> list[object]:
    return [
        pytest.param(
            case["name"],
            marks=pytest.mark.xfail(reason=case["split_reason"], strict=True),
            id=case["name"],
        )
        for case in MANIFEST["case"]
        if "split_reason" in case
    ]


def _without_controls(text: str) -> str:
    return "".join(char for char in text if unicodedata.category(char) != FORMAT_CATEGORY)


def _limitation_headings() -> set[str]:
    text = LIMITATIONS_ADR.read_text(encoding="utf-8")
    section = text.split("## Known limitations", 1)[1]
    return set(re.findall(r"^### (.+)$", section, flags=re.MULTILINE))


def _reasons() -> list[str]:
    reasons = []
    for case in MANIFEST["case"]:
        reasons.extend(case["limitations"].values())
        if "split_reason" in case:
            reasons.append(case["split_reason"])
    return reasons


@pytest.fixture(scope="module")
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


@pytest.mark.parametrize("line", _line_cases())
def test_repairs_extracted_line(fixer: Fixer, line: DocumentLine) -> None:
    repaired = fixer.fix(line.extracted)
    if line.comparison == "controls":
        assert _without_controls(repaired) == line.expected
    else:
        assert repaired == line.expected


@pytest.mark.parametrize("case", _split_cases())
def test_split_extraction_maps_one_line_to_each_sentence(fixer: Fixer, case: str) -> None:
    repaired = [fixer.fix(line) for line in _extracted_lines(case)]
    assert repaired == SOURCES


@pytest.mark.parametrize("sentence", SOURCES)
def test_source_sentences_are_left_unchanged(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(sentence) == sentence


def test_every_case_has_a_raw_extraction() -> None:
    names = {case["name"] for case in MANIFEST["case"]}
    assert names == {path.stem for path in CORPUS.glob("*__*.txt")}


def test_every_situation_names_one_sentence() -> None:
    situations = (CORPUS / "situations.txt").read_text(encoding="utf-8").splitlines()
    assert len(situations) == len(SOURCES)


@pytest.mark.parametrize("reason", _reasons())
def test_limitation_reasons_name_known_limitations(reason: str) -> None:
    assert set(reason.split(REASON_SEPARATOR)) <= _limitation_headings()


@pytest.mark.parametrize(
    "mode",
    [
        ShapingMode.SHAPE_ONLY,
        pytest.param(
            ShapingMode.SHAPE_AND_REVERSE,
            marks=pytest.mark.xfail(
                reason="ADR 0008 known limitations: Marks after their letter in visual order",
                strict=True,
            ),
        ),
    ],
)
def test_preshaping_keeps_harakat_that_repair_then_restores(
    arabic_pack: LanguagePack, fixer: Fixer, mode: ShapingMode
) -> None:
    # The lecture notes line fails above because its producer deleted the damma; Sahh's own
    # pre-shaping keeps it, so the sentence survives pre-shaping and repair intact.
    lecture_notes = SOURCES[0]
    shaped = PreshapeFactory(mode).create(arabic_pack).fix(lecture_notes)
    assert fixer.fix(shaped) == lecture_notes
