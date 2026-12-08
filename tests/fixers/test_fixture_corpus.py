import tomllib
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import pytest

from sahh.core.fixer import Fixer
from sahh.core.language_pack import LanguagePack
from sahh.fixers.baked_repair import BakedRepairFactory

CORPUS = Path(__file__).resolve().parents[1] / "fixtures" / "baked"
FORMAT_CATEGORY = "Cf"


@dataclass(frozen=True)
class CorpusLine:
    case: str
    number: int
    extracted: str
    expected: str
    comparison: str


def _corpus_lines() -> list[object]:
    manifest = tomllib.loads((CORPUS / "manifest.toml").read_text(encoding="utf-8"))
    sources = (CORPUS / "source.txt").read_text(encoding="utf-8").splitlines()
    params: list[object] = []
    for case in manifest["case"]:
        extracted = (CORPUS / f"{case['name']}.txt").read_text(encoding="utf-8").splitlines()
        assert len(extracted) == len(sources), case["name"]
        for number, (line, expected) in enumerate(zip(extracted, sources, strict=True), 1):
            marks = []
            if number in case["known_limitations"]:
                marks.append(pytest.mark.xfail(reason=case["limitation_reason"], strict=True))
            corpus_line = CorpusLine(case["name"], number, line, expected, case["comparison"])
            params.append(pytest.param(corpus_line, marks=marks, id=f"{case['name']}:{number}"))
    return params


def _letters(text: str) -> str:
    return "".join(
        char
        for char in text
        if not char.isspace() and unicodedata.category(char) != FORMAT_CATEGORY
    )


@pytest.fixture(scope="module")
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


@pytest.mark.parametrize("line", _corpus_lines())
def test_repairs_extracted_line(fixer: Fixer, line: CorpusLine) -> None:
    repaired = fixer.fix(line.extracted)
    if line.comparison == "letters":
        assert _letters(repaired) == _letters(line.expected)
    else:
        assert repaired == line.expected


@pytest.mark.parametrize(
    "sentence", (CORPUS / "source.txt").read_text(encoding="utf-8").splitlines()
)
def test_source_sentences_are_left_unchanged(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(sentence) == sentence
