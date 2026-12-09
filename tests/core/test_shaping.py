import pytest

from sahh.core.shaping import ContextualForms, JoiningType, ShapingTable
from sahh.errors import InvalidShapingDataError

BEH = "\u0628"
TATWEEL = "\u0640"
BEH_FORMS = ContextualForms("\ufe8f", "\ufe90", "\ufe91", "\ufe92")
LAM_ALEF = "\u0644\u0627"
LAM_ALEF_FORMS = ContextualForms("\ufefb", "\ufefc", None, None)


def _table() -> ShapingTable:
    return ShapingTable(
        unicode_version="17.0.0",
        joining_types={BEH: JoiningType.DUAL, TATWEEL: JoiningType.JOIN_CAUSING},
        forms={BEH: BEH_FORMS},
        ligatures={LAM_ALEF: LAM_ALEF_FORMS},
    )


def test_joining_types_use_the_unicode_letters() -> None:
    assert [joining_type.value for joining_type in JoiningType] == ["R", "D", "C", "T", "U"]


@pytest.mark.parametrize(
    ("joins_preceding", "joins_following", "expected"),
    [
        (False, False, "\ufe8f"),
        (True, False, "\ufe90"),
        (False, True, "\ufe91"),
        (True, True, "\ufe92"),
    ],
)
def test_forms_are_chosen_by_the_joined_sides(
    joins_preceding: bool, joins_following: bool, expected: str
) -> None:
    selected = BEH_FORMS.select(joins_preceding=joins_preceding, joins_following=joins_following)
    assert selected == expected


def test_missing_forms_select_none() -> None:
    assert LAM_ALEF_FORMS.select(joins_preceding=True, joins_following=True) is None


def test_listed_characters_keep_their_joining_type() -> None:
    assert _table().joining_type(BEH) is JoiningType.DUAL
    assert _table().joining_type(TATWEEL) is JoiningType.JOIN_CAUSING


@pytest.mark.parametrize("char", ["\u064e", "\u0301", "\u20dd", "\u200b"])
def test_unlisted_marks_and_format_characters_are_transparent(char: str) -> None:
    # ArabicShaping.txt: unlisted characters of category Mn, Me or Cf have joining type T.
    assert _table().joining_type(char) is JoiningType.TRANSPARENT


def test_listed_types_override_the_default() -> None:
    # ArabicShaping.txt lists ZWNJ, a format character, as non-joining.
    table = ShapingTable("17.0.0", {"\u200c": JoiningType.NON_JOINING}, {}, {})
    assert table.joining_type("\u200c") is JoiningType.NON_JOINING


@pytest.mark.parametrize("char", ["a", " ", "1", "\u05d0"])
def test_other_unlisted_characters_do_not_join(char: str) -> None:
    assert _table().joining_type(char) is JoiningType.NON_JOINING


def test_table_lists_the_characters_with_forms() -> None:
    assert _table().forms_of(BEH) == BEH_FORMS
    assert _table().forms_of("a") is None
    assert _table().ligature_of(LAM_ALEF) == LAM_ALEF_FORMS
    assert _table().ligature_of(BEH + BEH) is None


def test_table_mappings_are_read_only() -> None:
    table = _table()
    with pytest.raises(TypeError):
        table.forms[BEH] = BEH_FORMS  # type: ignore[index]


@pytest.mark.parametrize("form", ["", "ab"])
def test_forms_must_be_single_characters(form: str) -> None:
    with pytest.raises(InvalidShapingDataError, match="single character"):
        ContextualForms(form, None, None, None)


def test_forms_need_at_least_one_form() -> None:
    with pytest.raises(InvalidShapingDataError, match="at least one form"):
        ContextualForms(None, None, None, None)


@pytest.mark.parametrize("sequence", ["\u0644", "\u0644\u0627\u0627"])
def test_ligatures_join_exactly_two_characters(sequence: str) -> None:
    with pytest.raises(InvalidShapingDataError, match="two characters"):
        ShapingTable("17.0.0", {}, {}, {sequence: LAM_ALEF_FORMS})


def test_forms_are_keyed_by_single_characters() -> None:
    with pytest.raises(InvalidShapingDataError, match="single character"):
        ShapingTable("17.0.0", {}, {BEH + BEH: BEH_FORMS}, {})
