"""Differential tests of the shaper against arabic-reshaper, a development dependency only.

Every difference is intentional and has its own test below; ADR 0014 records why.
"""

import random
import unicodedata

import pytest
from arabic_reshaper import ArabicReshaper

from sahh.core.script import Script
from sahh.core.shaping import JoiningType
from sahh.fixers.preshape.shaper import Shaper

SEED = 20261209
CORPUS_SIZE = 5000
MAX_WORD_LETTERS = 7
MARK_PROBABILITY = 0.2
ZERO_WIDTH_JOINER = "\u200d"
ZERO_WIDTH_NON_JOINER = "\u200c"
TATWEEL = "\u0640"
LAM = "\u0644"
ALEF = "\u0627"
FATHA = "\u064e"
DAMMA = "\u064f"
MARKS = ("\u064b", FATHA, DAMMA, "\u0650", "\u0651", "\u0652", "\u0670")
# Settings that match Sahh's choices on harakat and word ligatures, which are tested on their own.
MATCHED_SETTINGS = {"delete_harakat": False, "ARABIC LIGATURE ALLAH": False}


@pytest.fixture(scope="module")
def shaper(arabic_script: Script) -> Shaper:
    assert arabic_script.shaping is not None
    return Shaper(arabic_script.shaping)


def _alphabet(shaper: Shaper) -> list[str]:
    letters = [
        char
        for char, joining_type in shaper.table.joining_types.items()
        if joining_type in {JoiningType.RIGHT, JoiningType.DUAL, JoiningType.NON_JOINING}
        and unicodedata.category(char) == "Lo"
    ]
    return [*sorted(letters), TATWEEL, ZERO_WIDTH_JOINER, ZERO_WIDTH_NON_JOINER, " "]


def _corpus(shaper: Shaper) -> list[str]:
    # A seeded generator keeps the corpus identical across runs.
    generator = random.Random(SEED)
    alphabet = _alphabet(shaper)
    words = []
    for _ in range(CORPUS_SIZE):
        letters = (
            generator.choice(alphabet)
            + (generator.choice(MARKS) if generator.random() < MARK_PROBABILITY else "")
            for _ in range(generator.randint(1, MAX_WORD_LETTERS))
        )
        words.append(unicodedata.normalize("NFC", "".join(letters)))
    return words


def _marked_lam_alef(word: str) -> bool:
    stripped = word.replace(LAM, "\0")
    return any(
        stripped[index] == "\0" and stripped[index + 1] in MARKS
        for index in range(len(stripped) - 1)
    )


def _marked_joiner(word: str) -> bool:
    return any(f"{ZERO_WIDTH_JOINER}{mark}" in word for mark in MARKS)


def test_shaping_matches_arabic_reshaper_on_a_generated_corpus(shaper: Shaper) -> None:
    reference = ArabicReshaper(configuration=MATCHED_SETTINGS)
    corpus = [
        word for word in _corpus(shaper) if not _marked_lam_alef(word) and not _marked_joiner(word)
    ]
    mismatches = [
        word
        for word in corpus
        if shaper.shape(word).replace(ZERO_WIDTH_JOINER, "") != reference.reshape(word)
    ]
    assert len(corpus) > CORPUS_SIZE // 2
    assert mismatches == []


def test_harakat_are_kept_where_arabic_reshaper_deletes_them(shaper: Shaper) -> None:
    word = f"\u0628{FATHA}\u0628"
    assert ArabicReshaper().reshape(word) == "\ufe91\ufe90"
    assert shaper.shape(word) == f"\ufe91{FATHA}\ufe90"


def test_the_allah_word_ligature_is_not_formed(shaper: Shaper) -> None:
    allah = "\u0627\u0644\u0644\u0647"
    assert ArabicReshaper().reshape(allah) == "\ufdf2"
    assert shaper.shape(allah) == "\ufe8d\ufedf\ufee0\ufeea"


def test_zero_width_joiner_is_kept_where_arabic_reshaper_drops_it(shaper: Shaper) -> None:
    word = f"\u0628{ZERO_WIDTH_JOINER}"
    assert ArabicReshaper(configuration=MATCHED_SETTINGS).reshape(word) == "\ufe91"
    assert shaper.shape(word) == f"\ufe91{ZERO_WIDTH_JOINER}"


def test_marks_after_a_zero_width_joiner_stay_in_place(shaper: Shaper) -> None:
    # arabic-reshaper drops the joiner and moves the mark onto the next letter.
    word = f"\u0628{ZERO_WIDTH_JOINER}{FATHA}\u0628"
    assert ArabicReshaper(configuration=MATCHED_SETTINGS).reshape(word) == f"\ufe91\ufe90{FATHA}"
    assert shaper.shape(word) == f"\ufe91{ZERO_WIDTH_JOINER}{FATHA}\ufe90"


def test_lam_and_alef_do_not_ligate_across_a_mark(shaper: Shaper) -> None:
    word = f"{LAM}{FATHA}{ALEF}"
    reference = ArabicReshaper(configuration=MATCHED_SETTINGS).reshape(word)
    assert reference.startswith("\ufefb")
    assert shaper.shape(word) == f"\ufedf{FATHA}\ufe8e"
    assert unicodedata.normalize("NFKC", shaper.shape(word)) == word
