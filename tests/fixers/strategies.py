"""Hypothesis strategies for clean Arabic sentences, shared by fixer property tests."""

import unicodedata

import arabic_reshaper
from hypothesis import strategies as st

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
