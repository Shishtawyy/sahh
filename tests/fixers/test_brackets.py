from sahh.core.script import MirroredPair
from sahh.fixers.common.brackets import pairs_are_balanced, repair_mirrored_pairs

PAIRS = (MirroredPair("(", ")"), MirroredPair("[", "]"), MirroredPair("<", ">"))


def test_swaps_a_pair_that_closes_before_it_opens() -> None:
    assert repair_mirrored_pairs("كلمة )مثال( [ب]", PAIRS) == "كلمة (مثال) [ب]"


def test_keeps_balanced_pairs() -> None:
    assert repair_mirrored_pairs("(أ) [(ب)]", PAIRS) == "(أ) [(ب)]"


def test_keeps_unbalanced_pairs_such_as_comparisons() -> None:
    assert repair_mirrored_pairs("أ > ب", PAIRS) == "أ > ب"
    assert repair_mirrored_pairs("1) أولا", PAIRS) == "1) أولا"


def test_nested_and_separate_pairs_are_balanced() -> None:
    assert pairs_are_balanced("a (b [c] d) e (f)", PAIRS)
    assert pairs_are_balanced("no brackets", PAIRS)


def test_a_pair_that_closes_before_it_opens_is_not_balanced() -> None:
    assert not pairs_are_balanced("a ) b ( c", PAIRS)


def test_a_lone_character_is_not_balanced() -> None:
    assert not pairs_are_balanced("x > 5", PAIRS)
    assert not pairs_are_balanced("(a (b)", PAIRS)
