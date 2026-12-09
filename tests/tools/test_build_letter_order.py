import hashlib
import math
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.letter_order import BOUNDARY, LetterOrderModel, OrderCalibration
from sahh.core.pack_loader import load_letter_order
from sahh.fixers.baked_repair.plain_order import OrderEvidence
from tools.letter_order import build_letter_order as builder
from tools.letter_order.build_letter_order import (
    SourceMismatchError,
    backoff_model,
    build_document,
    count_ngrams,
    fit_calibration,
    fragments,
    kneser_ney,
    letter_order_model,
    read_sources,
    rounded,
    split_held_out,
    training_words,
)

ALEF = "\u0627"
LAM = "\u0644"
BEH = "\u0628"
VOCABULARY = frozenset({"a", "b", "c", BOUNDARY})
CORPUS = ["ab", "abc", "ba", "cab", "abba", "c"] * 3
BIBLE = (
    '<?xml version="1.0" ?><cesDoc><text><body>'
    '<seg id="b.GEN.1.1" type="verse"> first verse </seg>'
    '<seg id="b.GEN.1.2" type="verse">second verse</seg>'
    '<seg id="b.GEN.1.3" type="verse">  </seg>'
    '<seg id="b.GEN.1.4" type="verse">second verse</seg>'
    "</body></text></cesDoc>"
)
COMMON_VOICE = "one\n\ntwo\none\n"


def _pin(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    bible = tmp_path / "Arabic.xml"
    voice = tmp_path / "sentence-collector.txt"
    bible.write_text(BIBLE, encoding="utf-8")
    voice.write_text(COMMON_VOICE, encoding="utf-8")
    digests = {
        "bible": hashlib.sha256(bible.read_bytes()).hexdigest(),
        "common_voice": hashlib.sha256(voice.read_bytes()).hexdigest(),
    }
    monkeypatch.setattr(builder, "SOURCE_DIGESTS", digests)
    return bible, voice


def test_sources_are_read_as_verses_and_distinct_sentences(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sources = read_sources(*_pin(monkeypatch, tmp_path))
    assert sources.bible == ("first verse", "second verse")
    assert sources.common_voice == ("one", "two")


def test_a_changed_source_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bible, voice = _pin(monkeypatch, tmp_path)
    voice.write_text(COMMON_VOICE + "three\n", encoding="utf-8")
    with pytest.raises(SourceMismatchError, match="SHA-256"):
        read_sources(bible, voice)


def test_a_missing_source_is_refused(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    bible, _ = _pin(monkeypatch, tmp_path)
    with pytest.raises(SourceMismatchError, match="not found"):
        read_sources(bible, tmp_path / "missing.txt")


def test_held_out_split_is_disjoint_complete_and_seeded() -> None:
    sentences = [str(number) for number in range(20)]
    training, held_out = split_held_out(sentences, 5, seed=1)
    assert len(held_out) == 5
    assert sorted(training + held_out, key=int) == sentences
    assert split_held_out(sentences, 5, seed=1) == (training, held_out)


def test_training_words_are_normalised_letter_runs() -> None:
    hamza_alef = "\u0623"
    fatha = "\u064e"
    line = f"{hamza_alef}{fatha}{LAM}{BEH} ab {BEH}\u0640{ALEF}, 12"
    assert training_words([line]) == [f"{ALEF}{LAM}{BEH}", f"{BEH}{ALEF}"]


def test_ngrams_are_counted_over_padded_words() -> None:
    counts = count_ngrams(["ab"], order=3)
    assert counts == {
        "a": 1,
        "b": 1,
        " ": 1,
        " a": 1,
        "ab": 1,
        "b ": 1,
        "  a": 1,
        " ab": 1,
        "ab ": 1,
    }


def _histories(order: int) -> list[str]:
    letters = sorted(VOCABULARY)
    histories = [""]
    for _ in range(order - 1):
        histories += [history + letter for history in histories for letter in letters]
    return sorted(set(histories))


def _toy_model(ngrams: dict[str, float], backoffs: dict[str, float]) -> LetterOrderModel:
    return LetterOrderModel(
        order=3,
        ngrams=ngrams,
        backoffs=backoffs,
        folding={},
        ignored=frozenset(),
        word_final_letters=frozenset({"c"}),
        word_initial_prefix="a",
        calibration=OrderCalibration(0.0, 0.0, 0.0, 0.0),
        word_evidence_limit=1.0,
    )


def _total(model: LetterOrderModel, history: str) -> float:
    return sum(10 ** model.log10_probability(history, letter) for letter in VOCABULARY)


def test_kneser_ney_distributions_sum_to_one() -> None:
    counts = count_ngrams(CORPUS, order=3)
    probabilities = kneser_ney(counts, 3, VOCABULARY, discount=0.75)
    ngrams, backoffs = backoff_model(probabilities, counts, 3, minimum_count=1)
    model = _toy_model(ngrams, backoffs)
    for history in _histories(3):
        assert _total(model, history) == pytest.approx(1.0)


def test_lower_orders_use_continuation_counts() -> None:
    # The boundary follows only "b" although it closes all three words, so its continuation
    # count is 1 of 6 against an occurrence count of 3 of 8.
    vocabulary = frozenset({"a", "b", "c", BOUNDARY})
    probabilities = kneser_ney(count_ngrams(["ab", "cb", "b"], 2), 2, vocabulary, 0.75)
    assert probabilities[BOUNDARY] == pytest.approx((0.25 + 0.75 * 4 / 4) / 6)


def test_word_start_ngrams_keep_occurrence_counts() -> None:
    # Only the boundary precedes an n-gram that starts a word, so its continuation count
    # would always be one and the word-start statistics would be lost.
    probabilities = kneser_ney(count_ngrams(["ab", "ab", "ab", "cb"], 3), 3, VOCABULARY, 0.75)
    expected = (3 - 0.75 + 0.75 * 2 * probabilities["a"]) / 4
    assert probabilities[BOUNDARY + "a"] == pytest.approx(expected)


def test_pruned_model_is_renormalised_by_its_backoff_weights() -> None:
    counts = count_ngrams(CORPUS, order=3)
    probabilities = kneser_ney(counts, 3, VOCABULARY, discount=0.75)
    ngrams, backoffs = backoff_model(probabilities, counts, 3, minimum_count=4)
    assert len(ngrams) < len(probabilities)
    model = _toy_model(ngrams, backoffs)
    for history in _histories(3):
        assert _total(model, history) == pytest.approx(1.0)


def test_rounding_removes_negative_zero() -> None:
    assert math.copysign(1.0, rounded({"a": -0.001}, 2)["a"]) == 1.0


@given(st.lists(st.text(min_size=1, max_size=40), max_size=10), st.integers(0, 100))
def test_fragments_are_runs_of_consecutive_words(lines: list[str], seed: int) -> None:
    lines = [line for line in lines if line.split()]
    for line, fragment in zip(lines, fragments(lines, seed, max_words=3), strict=True):
        words = fragment.split()
        assert 1 <= len(words) <= 3
        assert fragment in " ".join(line.split())


def test_calibration_separates_opposite_evidence() -> None:
    visual = OrderEvidence(likelihood_ratio=4.0, word_final_letters=1, prefix=1, words=3)
    logical = OrderEvidence(likelihood_ratio=-4.0, word_final_letters=-1, prefix=-1, words=3)
    calibration = fit_calibration([(visual, True), (logical, False)] * 5, 200, 0.1)
    assert calibration.likelihood_weight > 0
    assert calibration.intercept == pytest.approx(0.0)


def test_document_round_trips_through_the_pack_loader(tmp_path: Path) -> None:
    ngrams = {BOUNDARY: -0.5, ALEF: -0.5, LAM: -0.5, BEH: -1.0, "\u0629": -2.0, "\u0649": -2.0}
    model = letter_order_model(ngrams, {BOUNDARY: -0.25}, OrderCalibration(0.0, 1.0, 0.5, 0.25))
    path = tmp_path / "letter-order.toml"
    path.write_text(build_document(model), encoding="utf-8")
    assert load_letter_order(path) == model
