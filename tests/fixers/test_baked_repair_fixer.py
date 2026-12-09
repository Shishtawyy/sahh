import sys
from dataclasses import replace
from pathlib import Path
from unicodedata import bidirectional

import arabic_reshaper
import pytest
from bidi import get_display

from sahh.core.fixer import Fixer, FixerFactory
from sahh.core.fixer_registry import FixerRegistry
from sahh.core.language_pack import LanguagePack
from sahh.core.policy import apply_if_confident
from sahh.fixers.baked_repair import BakedRepairFactory
from sahh.fixers.baked_repair.fixer import BakedRepairFixer
from sahh.fixers.baked_repair.order import JoiningFormOrder
from sahh.fixers.baked_repair.plain_order import PLAIN_VISUAL_ORDER_THRESHOLD
from sahh.fixers.common.bidi import reorder_and_mirror, reorder_for_display
from sahh.fixers.common.lines import PARAGRAPH_SEPARATORS

RIGHT_TO_LEFT_EMBEDDING = chr(0x202B)
POP_DIRECTIONAL_FORMATTING = chr(0x202C)
SENTENCE = "ذهب الطلاب إلى المكتبة لاستعارة الكتب"
ICU_FRAGMENT = (
    "للحصول على مزيد من المعلومات حول هذه الشهادة، يُرجى التواصُل مع المشرف."
    '}zero{يتم تثبيت مرجع تصديق من قِبل "{orgName}" على جهازك.'
)
BRACKETED_SENTENCE = (
    "زار الطلاب المكتبة العامة (في وسط المدينة) لاستعارة الكتب الجديدة قبل الامتحان"
)
# Short everyday phrases that a reversed reading could also match; none may change.
CLEAN_PHRASES = (
    "شكرا لك",
    "شكرا جزيلا",
    "أهلا وسهلا",
    "اهلا",
    "شكرا لك يا صديقي",
    "أهلا وسهلا بكم جميعا",
    "صباح الخير",
    "كلمة المرور",
    "محمد علي",
    "لا",
    "نعم",
)


DOCUMENTS = Path(__file__).parents[1] / "fixtures" / "documents"


class FixedOrder:
    """Plain-order detector that gives every line the same score and records the lines."""

    def __init__(self, score: float) -> None:
        self.lines: list[str] = []
        self._score = score

    def score(self, line: str) -> float | None:
        self.lines.append(line)
        return self._score


def hex_codepoint(char: str) -> str:
    return f"U+{ord(char):04X}"


def _bake(text: str) -> str:
    return str(get_display(arabic_reshaper.reshape(text)))


@pytest.fixture
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


def test_factory_satisfies_the_plugin_contract(fixer: Fixer) -> None:
    factory = BakedRepairFactory()
    assert isinstance(factory, FixerFactory)
    assert isinstance(fixer, Fixer)
    assert factory.fixer_id == fixer.fixer_id == "baked_repair"
    assert factory.required_capabilities == frozenset({"baked_repair"})


def test_factory_is_registered_as_an_entry_point(arabic_pack: LanguagePack) -> None:
    registry = FixerRegistry.from_entry_points()
    assert registry.rejected == ()
    assert "baked_repair" in registry.compatible_fixer_ids(arabic_pack)


def test_repairs_shaped_visual_text(fixer: Fixer) -> None:
    assert fixer.fix(_bake(SENTENCE)) == SENTENCE


def test_repairs_shaped_text_in_logical_order(fixer: Fixer) -> None:
    assert fixer.fix(str(arabic_reshaper.reshape(SENTENCE))) == SENTENCE


def test_lines_of_base_letters_in_visual_order_are_reordered(fixer: Fixer) -> None:
    detection = fixer.detect(SENTENCE[::-1])
    assert fixer.fix(SENTENCE[::-1]) == SENTENCE
    assert detection.confidence >= PLAIN_VISUAL_ORDER_THRESHOLD
    assert "1 of 1 hold base letters in visual order" in detection.reason


def test_a_repeated_name_is_not_taken_for_visual_order(fixer: Fixer) -> None:
    # The name reads as a reversed Arabic word; repeating it adds no independent evidence.
    line = " ".join(["بيروت"] * 3)
    assert fixer.fix(line) == line
    assert fixer.detect(line).confidence == 0.0


def test_words_ending_like_the_reversed_article_do_not_mark_names(fixer: Fixer) -> None:
    # Each word ends in the reversed article and the names read reversed as readily as
    # forward, yet no word starts with a word-final letter.
    line = "بلا فعلا مثلا دي بي إم دبليو"
    assert fixer.fix(line) == line


def test_plain_visual_lines_with_mirrored_brackets_are_restored(
    fixer: Fixer, arabic_pack: LanguagePack
) -> None:
    pairs = arabic_pack.script.mirrored_pairs
    visual = reorder_and_mirror(BRACKETED_SENTENCE, pairs)
    assert visual != reorder_for_display(BRACKETED_SENTENCE)
    assert fixer.fix(visual) == BRACKETED_SENTENCE


def test_plain_visual_lines_with_unbalanced_brackets_are_not_read_as_mirrored(
    fixer: Fixer,
) -> None:
    # A fragment of an ICU plural message: its braces only balance across lines, so a
    # mirrored reading cannot be told from a plain one.
    sentence = ICU_FRAGMENT
    visual = reorder_for_display(sentence)
    assert fixer.fix(visual) in {sentence, visual}


def test_plain_lines_extracted_in_visual_order_are_restored(fixer: Fixer) -> None:
    extraction = (DOCUMENTS / "libreoffice-amiri__pdfminer.txt").read_text(encoding="utf-8")
    sentences = (DOCUMENTS / "source.txt").read_text(encoding="utf-8").splitlines()
    assert fixer.fix(extraction.splitlines()[2]) == sentences[1]
    assert fixer.fix(extraction.splitlines()[4]) == sentences[2]


def test_plain_lines_below_the_threshold_are_left_unchanged(arabic_pack: LanguagePack) -> None:
    fixer = BakedRepairFixer(
        arabic_pack.script, JoiningFormOrder(arabic_pack.script), FixedOrder(0.99)
    )
    assert fixer.fix(SENTENCE[::-1]) == SENTENCE[::-1]
    assert fixer.detect(SENTENCE[::-1]).confidence == 0.0


def test_a_reordering_that_does_not_reproduce_the_line_is_not_applied(
    arabic_pack: LanguagePack,
) -> None:
    # Read right to left, this visual line yields a logical line that UAX #9 lays out
    # differently, so the reordering would not be the inverse of the producer's.
    fixer = BakedRepairFixer(
        arabic_pack.script, JoiningFormOrder(arabic_pack.script), FixedOrder(1.0)
    )
    visual = reorder_for_display("{ $count } من أصل { $total } كلمات السر")
    assert fixer.fix(visual) == visual
    assert fixer.detect(visual).confidence == 0.0


def test_plain_order_is_not_judged_on_lines_with_presentation_forms(
    arabic_pack: LanguagePack,
) -> None:
    plain = FixedOrder(1.0)
    fixer = BakedRepairFixer(arabic_pack.script, JoiningFormOrder(arabic_pack.script), plain)
    assert fixer.fix(_bake(SENTENCE)) == SENTENCE
    assert plain.lines == []


def test_without_a_letter_order_model_plain_lines_are_left_unchanged(
    arabic_pack: LanguagePack,
) -> None:
    fixer = BakedRepairFactory().create(replace(arabic_pack, letter_order=None))
    assert fixer.fix(SENTENCE[::-1]) == SENTENCE[::-1]
    assert fixer.detect(SENTENCE[::-1]).confidence == 0.0


@pytest.mark.parametrize("phrase", CLEAN_PHRASES)
def test_clean_short_phrases_are_left_unchanged(fixer: Fixer, phrase: str) -> None:
    assert fixer.fix(phrase) == phrase
    assert fixer.detect(phrase).confidence == 0.0


def test_comparison_operators_keep_their_direction(fixer: Fixer) -> None:
    sentence = "إذا كان س > 5 فإن ص < 3"
    assert fixer.fix(_bake(sentence)) == sentence
    assert fixer.fix(str(arabic_reshaper.reshape(sentence))) == sentence


@pytest.mark.parametrize(
    "sentence",
    ["I love العربية very much", "Price: مائة دولار (USD) per unit"],
)
def test_repairs_baked_runs_inside_left_to_right_lines(fixer: Fixer, sentence: str) -> None:
    baked = str(get_display(arabic_reshaper.reshape(sentence), base_dir="L"))
    assert fixer.fix(baked) == sentence


def test_right_to_left_lines_with_long_latin_words_stay_right_to_left(fixer: Fixer) -> None:
    # Regression: more Latin than Arabic letters made this line read as left-to-right.
    assert fixer.fix(_bake("في Python من")) == "في Python من"


def test_form_feeds_stay_inside_a_line(fixer: Fixer) -> None:
    sentence = "مرحبا\fبالعالم"
    assert fixer.fix(_bake(sentence)) == sentence


@pytest.mark.parametrize("separator", sorted(PARAGRAPH_SEPARATORS), ids=hex_codepoint)
def test_paragraph_separators_end_lines_in_place(fixer: Fixer, separator: str) -> None:
    baked = f"{_bake('بكم')}{separator}{_bake('مرحبا')}"
    assert fixer.fix(baked) == f"بكم{separator}مرحبا"


def test_paragraph_separators_are_the_bidi_paragraph_class() -> None:
    paragraph_class = {
        char for char in map(chr, range(sys.maxunicode + 1)) if bidirectional(char) == "B"
    }
    assert set(PARAGRAPH_SEPARATORS) == paragraph_class


@pytest.mark.xfail(
    reason="ADR 0013: isolated forms carry no order evidence, so the line is not reordered",
    strict=True,
)
def test_reorders_lines_whose_letters_never_join(fixer: Fixer) -> None:
    assert fixer.fix(_bake("أن أن")) == "أن أن"


def test_lines_whose_letters_never_join_are_folded_in_place(fixer: Fixer) -> None:
    assert fixer.fix(_bake("أن أن")) == "نأ نأ"


def test_repairs_each_line_and_preserves_line_endings(fixer: Fixer) -> None:
    baked = f"{_bake(SENTENCE)}\r\nPython\n\n{_bake('مرحبا بالعالم')}\n"
    assert fixer.fix(baked) == f"{SENTENCE}\r\nPython\n\nمرحبا بالعالم\n"


def test_clean_text_is_unchanged(fixer: Fixer) -> None:
    text = f"{SENTENCE}\nلا يوجد اتصال بالإنترنت\n"
    assert fixer.fix(text) == text


def test_baked_text_is_detected_with_high_confidence(fixer: Fixer) -> None:
    detection = fixer.detect(_bake(SENTENCE))
    assert detection.confidence == 1.0
    assert "1 of 1" in detection.reason


def test_clean_text_is_not_detected(fixer: Fixer) -> None:
    assert fixer.detect(SENTENCE).confidence == 0.0


def test_text_without_script_letters_is_not_detected(fixer: Fixer) -> None:
    detection = fixer.detect("plain ASCII text ﻡ")
    assert detection.confidence == 0.0
    assert fixer.fix("plain ASCII text ﻡ") == "plain ASCII text ﻡ"


def test_confidence_is_weighted_by_script_letters_per_line(fixer: Fixer) -> None:
    detection = fixer.detect(f"{_bake('مرحبا')}\nمرحبا")
    assert detection.confidence == pytest.approx(0.5)
    assert "1 of 2" in detection.reason


def test_lines_with_lone_surrogates_are_left_unchanged(fixer: Fixer) -> None:
    line = f"{_bake('مرحبا بكم')} {chr(0xD800)}"
    assert fixer.fix(line) == line
    assert fixer.detect(line).confidence == 0.0


@pytest.mark.parametrize("phrase", ["يا ﷲ", "عن ﷺ", "قال ﷺ لهم"])
def test_typed_word_ligatures_are_no_evidence_of_baking(fixer: Fixer, phrase: str) -> None:
    assert fixer.fix(phrase) == phrase
    assert fixer.detect(phrase).confidence == 0.0


def test_word_ligatures_are_folded_in_baked_lines(fixer: Fixer) -> None:
    # arabic-reshaper shapes this word to U+FDF2 by default.
    assert fixer.fix(_bake("قال الله لهم")) == "قال الله لهم"


def test_symbols_in_baked_lines_are_kept(fixer: Fixer) -> None:
    # The rial sign is the only symbol among the presentation forms that NFKC decomposes.
    sentence = "السعر خمسة ﷼ فقط"
    assert fixer.fix(_bake(sentence)) == sentence


def test_clean_lines_with_word_ligatures_survive_a_confident_repair(fixer: Fixer) -> None:
    outcome = apply_if_confident(fixer, f"{_bake('مرحبا بكم سلام عليكم')}\nيا ﷲ\n")
    assert outcome.applied
    assert outcome.text == "مرحبا بكم سلام عليكم\nيا ﷲ\n"


def test_transposed_lam_alef_line_is_left_unchanged(fixer: Fixer) -> None:
    # Regression: a logical line extracted by Poppler from a Chromium PDF was reversed.
    line = f"{RIGHT_TO_LEFT_EMBEDDING}ال يوجد اتصال باإلنترنت{POP_DIRECTIONAL_FORMATTING}"
    assert fixer.fix(line) == line
