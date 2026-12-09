import math
from dataclasses import replace

import pytest

from sahh.core.letter_order import BOUNDARY, LetterOrderModel, OrderCalibration
from sahh.errors import InvalidLetterOrderDataError

CALIBRATION = OrderCalibration(
    intercept=0.0, likelihood_weight=1.0, word_final_weight=0.5, prefix_weight=0.25
)
# A trigram table over the letters a, b and c small enough to follow by hand.
TRIGRAMS = {
    " ": -0.6,
    "a": -0.4,
    "b": -0.7,
    "c": -0.9,
    " a": -0.2,
    "ab": -0.1,
    "  a": -0.05,
}
BACKOFFS = {" ": -0.3, "a": -0.25, "  ": -0.1, " a": -0.15}


def _model(**changes: object) -> LetterOrderModel:
    model = LetterOrderModel(
        order=3,
        ngrams=TRIGRAMS,
        backoffs=BACKOFFS,
        folding={"\u00e1": "a"},
        ignored=frozenset({"-"}),
        word_final_letters=frozenset({"c"}),
        word_initial_prefix="ab",
        calibration=CALIBRATION,
        word_evidence_limit=3.0,
    )
    return replace(model, **changes)  # type: ignore[arg-type]


def test_alphabet_is_the_unigram_letters_without_the_boundary() -> None:
    assert _model().alphabet == frozenset({"a", "b", "c"})


def test_known_characters_include_folded_and_ignored_ones() -> None:
    model = _model()
    assert model.knows("a")
    assert model.knows("\u00e1")
    assert model.knows("-")
    assert not model.knows("d")


def test_stored_ngram_is_returned_as_is() -> None:
    assert _model().log10_probability("  ", "a") == pytest.approx(-0.05)


def test_unseen_ngram_backs_off_to_the_shorter_history() -> None:
    # " ab" is not stored: backoff of " a" plus the stored bigram "ab".
    assert _model().log10_probability(" a", "b") == pytest.approx(-0.15 - 0.1)


def test_backoff_continues_down_to_the_unigram() -> None:
    # Neither "abc" nor "bc" is stored, and "ab" and "b" have no backoff weight.
    assert _model().log10_probability("ab", "c") == pytest.approx(-0.9)


def test_word_log_likelihood_scores_the_padded_word_in_natural_log() -> None:
    # "  ab ": P(a|"  ") + P(b|" a") + P(" "|"ab") = -0.05 - 0.25 - 0.6 in base 10.
    expected = (-0.05 - 0.25 - 0.6) * math.log(10)
    assert _model().word_log_likelihood("ab") == pytest.approx(expected)


def test_words_fold_letters_skip_marks_and_ignored_characters() -> None:
    assert _model().words("ab-a c\u00e1b\u0301 1b") == ["aba", "cab", "b"]


def test_words_split_on_unknown_letters() -> None:
    assert _model().words("adb") == ["a", "b"]


def test_mappings_are_read_only() -> None:
    model = _model()
    with pytest.raises(TypeError):
        model.ngrams["d"] = -1.0  # type: ignore[index]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"order": 1}, "order"),
        ({"ngrams": {**TRIGRAMS, "abca": -1.0}}, "longer than the order"),
        ({"backoffs": {**BACKOFFS, "abc": -1.0}}, "backoff"),
        ({"ngrams": {**TRIGRAMS, "ab": 0.5}}, "probability"),
        ({"ngrams": {**TRIGRAMS, "ab": math.nan}}, "probability"),
        ({"backoffs": {**BACKOFFS, "a": math.inf}}, "finite"),
        ({"ngrams": {k: v for k, v in TRIGRAMS.items() if k != BOUNDARY}}, "boundary"),
        ({"folding": {"\u00e1": "d"}}, "alphabet"),
        ({"word_final_letters": frozenset({"d"})}, "alphabet"),
        ({"word_initial_prefix": "ad"}, "alphabet"),
        ({"word_initial_prefix": ""}, "prefix"),
        ({"word_evidence_limit": 0.0}, "limit"),
    ],
)
def test_invalid_models_are_rejected(changes: dict[str, object], message: str) -> None:
    with pytest.raises(InvalidLetterOrderDataError, match=message):
        _model(**changes)


def test_calibration_weights_must_be_finite() -> None:
    with pytest.raises(InvalidLetterOrderDataError, match="calibration"):
        replace(CALIBRATION, intercept=math.nan)


def test_words_end_at_a_trailing_separator() -> None:
    assert _model().words("ab. ") == ["ab"]


def test_letters_outside_the_alphabet_have_no_probability() -> None:
    with pytest.raises(KeyError):
        _model().log10_probability("", "d")
