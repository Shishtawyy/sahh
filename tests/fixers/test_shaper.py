import pytest

from sahh.core.script import Script
from sahh.fixers.preshape.shaper import Shaper, move_marks_before_bases

FATHA = "\u064e"
KASRA = "\u0650"
DAMMA = "\u064f"
SHADDA = "\u0651"
ZERO_WIDTH_JOINER = "\u200d"
ZERO_WIDTH_NON_JOINER = "\u200c"
TATWEEL = "\u0640"


@pytest.fixture(scope="module")
def shaper(arabic_script: Script) -> Shaper:
    assert arabic_script.shaping is not None
    return Shaper(arabic_script.shaping)


@pytest.mark.parametrize(
    ("text", "shaped"),
    [
        ("\u0628", "\ufe8f"),
        ("\u0628\u0628", "\ufe91\ufe90"),
        ("\u0628\u0628\u0628", "\ufe91\ufe92\ufe90"),
        ("\u0627\u0628", "\ufe8d\ufe8f"),
        ("\u0628\u0627\u0628", "\ufe91\ufe8e\ufe8f"),
        ("\u0621\u0628", "\ufe80\ufe8f"),
        ("\u0628 \u0628", "\ufe8f \ufe8f"),
    ],
    ids=["isolated", "initial-final", "medial", "right-joining", "alef-breaks", "hamza", "space"],
)
def test_letters_take_the_form_of_their_joined_sides(
    shaper: Shaper, text: str, shaped: str
) -> None:
    assert shaper.shape(text) == shaped


def test_harakat_are_kept_and_skipped_when_joining(shaper: Shaper) -> None:
    assert shaper.shape(f"\u0628{FATHA}\u0628{KASRA}") == f"\ufe91{FATHA}\ufe90{KASRA}"


def test_tatweel_joins_both_neighbours_and_stays(shaper: Shaper) -> None:
    assert shaper.shape(f"\u0628{TATWEEL}\u0628") == f"\ufe91{TATWEEL}\ufe90"
    assert shaper.shape(f"{TATWEEL}\u0628") == f"{TATWEEL}\ufe90"


def test_zero_width_joiner_forces_joining(shaper: Shaper) -> None:
    assert shaper.shape(f"\u0628{ZERO_WIDTH_JOINER}") == f"\ufe91{ZERO_WIDTH_JOINER}"
    assert shaper.shape(f"{ZERO_WIDTH_JOINER}\u0628") == f"{ZERO_WIDTH_JOINER}\ufe90"


def test_zero_width_non_joiner_breaks_joining(shaper: Shaper) -> None:
    text = f"\u0628{ZERO_WIDTH_NON_JOINER}\u0628"
    assert shaper.shape(text) == f"\ufe8f{ZERO_WIDTH_NON_JOINER}\ufe8f"


@pytest.mark.parametrize(
    ("text", "shaped"),
    [
        ("\u0644\u0627", "\ufefb"),
        ("\u0628\u0644\u0627", "\ufe91\ufefc"),
        ("\u0644\u0622", "\ufef5"),
        ("\u0644\u0623\u0628", "\ufef7\ufe8f"),
        ("\u0628\u0644\u0625", "\ufe91\ufefa"),
        (f"\u0644\u0627{FATHA}", f"\ufefb{FATHA}"),
    ],
)
def test_lam_and_alef_form_a_ligature(shaper: Shaper, text: str, shaped: str) -> None:
    assert shaper.shape(text) == shaped


def test_a_mark_between_lam_and_alef_keeps_two_letters(shaper: Shaper) -> None:
    # A ligature would move the mark after the alef; folding with NFKC would then no longer
    # give back the input.
    assert shaper.shape(f"\u0644{FATHA}\u0627") == f"\ufedf{FATHA}\ufe8e"


def test_letters_without_forms_neither_change_nor_join(shaper: Shaper) -> None:
    dotless_beh_variant = "\u0750"
    text = f"\u0628{dotless_beh_variant}\u0628"
    assert shaper.shape(text) == f"\ufe8f{dotless_beh_variant}\ufe8f"


def test_a_dual_joining_letter_without_initial_forms_joins_only_backwards(
    shaper: Shaper,
) -> None:
    noon_ghunna = "\u06ba"
    assert shaper.shape(f"\u0628{noon_ghunna}\u0628") == "\ufe91\ufb9f\ufe8f"


def test_other_scripts_and_presentation_forms_are_unchanged(shaper: Shaper) -> None:
    text = "abc 123 \ufe91\ufe90 \u05d0"
    assert shaper.shape(text) == text


def test_word_ligatures_are_not_formed(shaper: Shaper) -> None:
    assert shaper.shape("\u0627\u0644\u0644\u0647") == "\ufe8d\ufedf\ufee0\ufeea"


@pytest.mark.parametrize(
    ("text", "moved"),
    [
        (f"\u0628{KASRA}\u0643{DAMMA}", f"{KASRA}\u0628{DAMMA}\u0643"),
        (f"\u0628{SHADDA}{FATHA}", f"{FATHA}{SHADDA}\u0628"),
        (f"\ufe91{FATHA}", f"{FATHA}\ufe91"),
        (f"{FATHA}\u0628", f"{FATHA}\u0628"),
        (f" {FATHA}", f" {FATHA}"),
    ],
    ids=["each-letter", "stacked-marks", "presentation-form", "leading-mark", "after-space"],
)
def test_marks_move_before_their_base(text: str, moved: str) -> None:
    assert move_marks_before_bases(text) == moved


@pytest.mark.parametrize(
    "text",
    [
        "cafe\u0301",
        "abc \u2067\u0645\u0631\u062d\u0628\u0627\u2069 def",
        "\u0628\u200e\u0627",
        "\u0628\u061c\u0627",
        f"\u0628{ZERO_WIDTH_JOINER}{FATHA}",
    ],
    ids=["latin-mark", "isolate-controls", "left-to-right-mark", "arabic-letter-mark", "joiner"],
)
def test_only_marks_on_right_to_left_letters_move(text: str) -> None:
    assert move_marks_before_bases(text) == text
