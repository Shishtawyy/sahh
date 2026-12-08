import unicodedata

import arabic_reshaper
import pytest
from bidi import get_display
from hypothesis import given
from hypothesis import strategies as st

from lafz.core.fixer import Fixer
from lafz.core.language_pack import LanguagePack
from lafz.fixers.baked_repair import BakedRepairFactory

WORDS = [
    "في",
    "من",
    "على",
    "إلى",
    "عن",
    "أن",
    "هذا",
    "هذه",
    "التي",
    "الذي",
    "كان",
    "يكون",
    "كل",
    "بعد",
    "قبل",
    "بين",
    "حتى",
    "لكن",
    "لا",
    "ما",
    "هو",
    "هي",
    "نحن",
    "أنت",
    "الكتاب",
    "المدرسة",
    "الطالب",
    "المعلم",
    "الحكومة",
    "الشركة",
    "العمل",
    "الوقت",
    "اليوم",
    "السنة",
    "العالم",
    "الناس",
    "البيت",
    "الطريق",
    "السيارة",
    "المدينة",
    "القاهرة",
    "الرياض",
    "بيروت",
    "تونس",
    "الجزائر",
    "العربية",
    "اللغة",
    "الجديد",
    "الكبير",
    "الصغير",
    "جميل",
    "سريع",
    "كتب",
    "قرأ",
    "ذهب",
    "جاء",
    "قال",
    "يعمل",
    "يدرس",
    "يكتب",
    "مشروع",
    "برنامج",
    "نظام",
    "بيانات",
    "شبكة",
    "حاسوب",
    "لاستعارة",
    "بالإنترنت",
    "الاصطناعي",
    "الله",
    "للذكاء",
    "والسلام",
    "سلام",
    "مرحبا",
    "شكرا",
]
JOINED_FORM_SUFFIXES = ("INITIAL FORM", "MEDIAL FORM", "FINAL FORM")
EMBEDDED_TOKENS = ("2024", "10:30", "Python", "(مثال)", "،", "؟", ".", "> 5", "< 3", "«نص»")


def _carries_order_evidence(words: list[str]) -> bool:
    # Joining forms are the order evidence that holds for every line. A line whose letters all
    # take isolated forms depends on lexical evidence, which unit tests of LexicalOrder cover.
    return any(_joins(arabic_reshaper.reshape(word)) for word in words)


def _joins(shaped: str) -> bool:
    return any(unicodedata.name(char, "").endswith(JOINED_FORM_SUFFIXES) for char in shaped)


arabic_words = st.lists(st.sampled_from(WORDS), min_size=2, max_size=8).filter(
    _carries_order_evidence
)
sentences = st.builds(
    lambda words, extra, position: " ".join([*words[:position], *extra, *words[position:]]),
    arabic_words,
    st.lists(st.sampled_from(EMBEDDED_TOKENS), max_size=1),
    st.integers(min_value=1, max_value=8),
)


LATIN_WORDS = ("the", "report", "lists", "code", "release", "version", "notes", "from")


left_to_right_sentences = st.builds(
    lambda before, arabic, after: " ".join([*before, *arabic, *after]),
    st.lists(st.sampled_from(LATIN_WORDS), min_size=4, max_size=6),
    arabic_words.filter(lambda words: len(words) <= 2),
    st.lists(st.sampled_from(LATIN_WORDS), min_size=1, max_size=3),
)


@pytest.fixture(scope="module")
def fixer(arabic_pack: LanguagePack) -> Fixer:
    return BakedRepairFactory().create(arabic_pack)


@given(sentence=sentences)
def test_repair_inverts_shaping_and_visual_reordering(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(str(get_display(arabic_reshaper.reshape(sentence)))) == sentence


@given(sentence=sentences)
def test_repair_inverts_shaping_alone(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(str(arabic_reshaper.reshape(sentence))) == sentence


@given(sentence=sentences)
def test_clean_text_is_a_fixed_point(fixer: Fixer, sentence: str) -> None:
    assert fixer.fix(sentence) == sentence


@given(sentence=left_to_right_sentences)
def test_repair_inverts_baking_inside_left_to_right_lines(fixer: Fixer, sentence: str) -> None:
    baked = str(get_display(arabic_reshaper.reshape(sentence), base_dir="L"))
    assert fixer.fix(baked) == sentence


@given(text=st.text())
def test_repair_is_total(fixer: Fixer, text: str) -> None:
    repaired = fixer.fix(text)
    assert isinstance(repaired, str)
    assert fixer.detect(text).confidence >= 0.0


@given(
    sentence=sentences,
    surrogate=st.characters(categories=["Cs"]),
    position=st.integers(min_value=0),
)
def test_repair_is_total_on_baked_text_with_lone_surrogates(
    fixer: Fixer, sentence: str, surrogate: str, position: int
) -> None:
    # Lone surrogates reach the fixer from text decoded with errors="surrogateescape".
    baked = str(get_display(arabic_reshaper.reshape(sentence)))
    index = position % (len(baked) + 1)
    text = baked[:index] + surrogate + baked[index:]
    assert fixer.fix(text) == text
