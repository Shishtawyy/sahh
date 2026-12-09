import hashlib
import tomllib
from pathlib import Path

import pytest

from tools.unicode.build_shaping_data import (
    SOURCE_DIGESTS,
    UNICODE_VERSION,
    ShapingSources,
    SourceMismatchError,
    build_shaping_document,
    read_sources,
)

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = ROOT / "src" / "sahh" / "packs" / "shaping" / "arab.toml"

ARABIC_SHAPING = """\
# ArabicShaping-17.0.0.txt
# Date: 2025-08-14
0621; HAMZA; U; No_Joining_Group
0622; MADDA ON ALEF; R; ALEF
0627; ALEF; R; ALEF
0628; BEH; D; BEH
0640; TATWEEL; C; No_Joining_Group
0644; LAM; D; LAM
0750; DOTLESS BEH WITH 3 DOTS BELOW; D; BEH
200C; ZERO WIDTH NON-JOINER; U; No_Joining_Group
200D; ZERO WIDTH JOINER; C; No_Joining_Group
"""

UNICODE_DATA = """\
0020;SPACE;Zs;0;WS;;;;;N;;;;;
0621;ARABIC LETTER HAMZA;Lo;0;AL;;;;;N;;;;;
0622;ARABIC LETTER ALEF WITH MADDA ABOVE;Lo;0;AL;0627 0653;;;;N;;;;;
0627;ARABIC LETTER ALEF;Lo;0;AL;;;;;N;;;;;
0628;ARABIC LETTER BEH;Lo;0;AL;;;;;N;;;;;
0640;ARABIC TATWEEL;Lm;0;AL;;;;;N;;;;;
0644;ARABIC LETTER LAM;Lo;0;AL;;;;;N;;;;;
064E;ARABIC FATHA;Mn;30;NSM;;;;;N;;;;;
0750;ARABIC LETTER BEH WITH THREE DOTS HORIZONTALLY BELOW;Lo;0;AL;;;;;N;;;;;
200C;ZERO WIDTH NON-JOINER;Cf;0;BN;;;;;N;;;;;
200D;ZERO WIDTH JOINER;Cf;0;BN;;;;;N;;;;;
FBE8;ARABIC LETTER BEH INITIAL FORM DUPLICATE;Lo;0;AL;<initial> 0628;;;;N;;;;;
FC90;ARABIC LIGATURE ALEF MAKSURA WITH SUPERSCRIPT ALEF;Lo;0;AL;<final> 0649 0670;;;;N;;;;;
FE76;ARABIC FATHA ISOLATED FORM;Lo;0;AL;<isolated> 0020 064E;;;;N;;;;;
FE80;ARABIC LETTER HAMZA ISOLATED FORM;Lo;0;AL;<isolated> 0621;;;;N;;;;;
FE81;ARABIC LETTER ALEF WITH MADDA ABOVE ISOLATED FORM;Lo;0;AL;<isolated> 0622;;;;N;;;;;
FE82;ARABIC LETTER ALEF WITH MADDA ABOVE FINAL FORM;Lo;0;AL;<final> 0622;;;;N;;;;;
FE8D;ARABIC LETTER ALEF ISOLATED FORM;Lo;0;AL;<isolated> 0627;;;;N;;;;;
FE8E;ARABIC LETTER ALEF FINAL FORM;Lo;0;AL;<final> 0627;;;;N;;;;;
FE8F;ARABIC LETTER BEH ISOLATED FORM;Lo;0;AL;<isolated> 0628;;;;N;;;;;
FE90;ARABIC LETTER BEH FINAL FORM;Lo;0;AL;<final> 0628;;;;N;;;;;
FE91;ARABIC LETTER BEH INITIAL FORM;Lo;0;AL;<initial> 0628;;;;N;;;;;
FE92;ARABIC LETTER BEH MEDIAL FORM;Lo;0;AL;<medial> 0628;;;;N;;;;;
FEF5;ARABIC LIGATURE LAM WITH ALEF WITH MADDA ISOLATED;Lo;0;AL;<isolated> 0644 0622;;;;N;;;;;
FEF6;ARABIC LIGATURE LAM WITH ALEF WITH MADDA FINAL;Lo;0;AL;<final> 0644 0622;;;;N;;;;;
"""

LETTER_RANGES = ((0x0600, 0x06FF), (0x0750, 0x077F))
PRESENTATION_RANGES = ((0xFB50, 0xFDFF), (0xFE70, 0xFEFF))


def _document() -> dict[str, object]:
    sources = ShapingSources(ARABIC_SHAPING, UNICODE_DATA)
    return tomllib.loads(
        build_shaping_document(sources, "Arab", LETTER_RANGES, PRESENTATION_RANGES)
    )


def test_document_names_the_script_and_unicode_version() -> None:
    document = _document()
    assert document["script"] == "Arab"
    assert document["unicode_version"] == UNICODE_VERSION == "17.0.0"


def test_joining_types_cover_letters_marks_and_joiner_controls() -> None:
    assert _document()["joining_types"] == {
        "C": ["0640-0640", "200D-200D"],
        "D": ["0628-0628", "0644-0644", "0750-0750"],
        "R": ["0622-0622", "0627-0627"],
        "T": ["064E-064E"],
        "U": ["0621-0621", "200C-200C"],
    }


def test_forms_come_from_single_letter_decompositions() -> None:
    forms = _document()["forms"]
    assert forms == {
        "0621": ["FE80", "", "", ""],
        "0622": ["FE81", "FE82", "", ""],
        "0627": ["FE8D", "FE8E", "", ""],
        "0628": ["FE8F", "FE90", "FE91", "FE92"],
    }


def test_presentation_forms_b_win_over_duplicates_in_forms_a() -> None:
    forms = _document()["forms"]
    assert isinstance(forms, dict)
    assert forms["0628"][2] == "FE91"


def test_ligatures_join_a_lam_group_letter_and_an_alef_group_letter() -> None:
    assert _document()["ligatures"] == {"0644 0622": ["FEF5", "FEF6", "", ""]}


def test_mark_forms_and_optional_ligatures_are_left_out() -> None:
    text = build_shaping_document(
        ShapingSources(ARABIC_SHAPING, UNICODE_DATA), "Arab", LETTER_RANGES, PRESENTATION_RANGES
    )
    assert "FE76" not in text
    assert "FC90" not in text


def test_document_is_deterministic() -> None:
    sources = ShapingSources(ARABIC_SHAPING, UNICODE_DATA)
    first = build_shaping_document(sources, "Arab", LETTER_RANGES, PRESENTATION_RANGES)
    second = build_shaping_document(sources, "Arab", LETTER_RANGES, PRESENTATION_RANGES)
    assert first == second


def _write_sources(directory: Path, shaping: str, data: str) -> None:
    (directory / "ArabicShaping.txt").write_text(shaping, encoding="utf-8")
    (directory / "UnicodeData.txt").write_text(data, encoding="utf-8")


def test_read_sources_rejects_files_of_another_release(tmp_path: Path) -> None:
    _write_sources(tmp_path, ARABIC_SHAPING, UNICODE_DATA)
    with pytest.raises(SourceMismatchError, match="SHA-256"):
        read_sources(tmp_path)


def test_read_sources_names_a_missing_file(tmp_path: Path) -> None:
    with pytest.raises(SourceMismatchError, match=r"ArabicShaping\.txt"):
        read_sources(tmp_path)


def test_pinned_digests_are_sha256() -> None:
    assert set(SOURCE_DIGESTS) == {"ArabicShaping.txt", "UnicodeData.txt"}
    assert all(
        len(digest) == hashlib.sha256().digest_size * 2 for digest in SOURCE_DIGESTS.values()
    )


def test_committed_data_is_generated() -> None:
    assert COMMITTED.read_text(encoding="utf-8").startswith(
        "# Generated by tools/unicode/build_shaping_data.py"
    )
