from lafz.core.script import MirroredPair
from lafz.fixers.baked_repair.brackets import repair_mirrored_pairs

PAIRS = (MirroredPair("(", ")"), MirroredPair("[", "]"), MirroredPair("<", ">"))


def test_swaps_a_pair_that_closes_before_it_opens() -> None:
    assert repair_mirrored_pairs("كلمة )مثال( [ب]", PAIRS) == "كلمة (مثال) [ب]"


def test_keeps_balanced_pairs() -> None:
    assert repair_mirrored_pairs("(أ) [(ب)]", PAIRS) == "(أ) [(ب)]"


def test_keeps_unbalanced_pairs_such_as_comparisons() -> None:
    assert repair_mirrored_pairs("أ > ب", PAIRS) == "أ > ب"
    assert repair_mirrored_pairs("1) أولا", PAIRS) == "1) أولا"
