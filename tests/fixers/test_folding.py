from sahh.core.script import Script
from sahh.fixers.baked_repair.folding import fold_presentation_forms


def test_folds_contextual_forms_to_base_letters(arabic_script: Script) -> None:
    assert fold_presentation_forms("ﻣﺮﺣﺒﺎ", arabic_script) == "مرحبا"


def test_expands_lam_alef_ligature_in_logical_order(arabic_script: Script) -> None:
    assert fold_presentation_forms("ﻻ", arabic_script) == "لا"


def test_leaves_characters_outside_presentation_blocks(arabic_script: Script) -> None:
    text = "Python ١٢٣ (A) ٪ ﬁ"
    assert fold_presentation_forms(text, arabic_script) == text
