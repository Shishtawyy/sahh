from pathlib import Path

import pytest

from sahh.fixers.baked_repair.plain_order import PLAIN_VISUAL_ORDER_THRESHOLD
from tests.benchmarks.plain_order import (
    DEVELOPMENT,
    HELD_OUT,
    Benchmark,
    Tally,
    arabic_detector,
    composition,
    evaluate,
    length_label,
    read_lines,
    real_visual_lines,
    render_table,
    run_benchmark,
)

PAGE = Path(__file__).parents[2] / "docs" / "benchmarks" / "plain-order-detection.md"
ACCEPTED_FALSE_POSITIVE_RATE = 0.001
MINIMUM_CLEAN_LINES = 10_000
SALAM = "\u0627\u0644\u0633\u0644\u0627\u0645 \u0639\u0644\u064a\u0643\u0645"


@pytest.mark.parametrize(
    ("words", "label"),
    [(0, "no words"), (1, "1 word"), (3, "2-3 words"), (4, "4-7 words"), (30, "8+ words")],
)
def test_lines_are_bucketed_by_word_count(words: int, label: str) -> None:
    assert length_label(words) == label


def test_rates_are_undefined_without_lines() -> None:
    tally = Tally("empty")
    assert (tally.false_positive_rate, tally.recall, tally.precision) == (None, None, None)


def test_rates_come_from_the_counts() -> None:
    tally = Tally("row", clean=200, false_positives=1, visual=100, detected=49)
    assert tally.false_positive_rate == pytest.approx(0.005)
    assert tally.recall == pytest.approx(0.49)
    assert tally.precision == pytest.approx(0.98)


def test_a_clean_line_and_its_visual_version_are_both_scored() -> None:
    tallies = evaluate([SALAM], arabic_detector(), PLAIN_VISUAL_ORDER_THRESHOLD)
    assert [tally.label for tally in tallies] == ["2-3 words", "All lines"]
    assert (tallies[-1].clean, tallies[-1].visual, tallies[-1].false_positives) == (1, 1, 0)


def test_composition_counts_short_mixed_and_vocalised_lines() -> None:
    counts = composition(
        [SALAM, "Wi-Fi \u0645\u062a\u0635\u0644 2", "\u0643\u064e\u062a\u064e\u0628\u064e"]
    )
    assert counts == {
        "lines": 3,
        "up to 3 words": 3,
        "with Latin letters": 1,
        "with digits": 1,
        "with harakat": 1,
    }


def test_table_rows_show_rates_as_percentages() -> None:
    table = render_table([Tally("All lines", clean=4, false_positives=0, visual=4, detected=2)])
    assert table.splitlines()[-1] == "| All lines | 4 | 0 | 0.00 % | 4 | 2 | 50.00 % | 100.00 % |"


def test_the_real_visual_lines_are_the_arabic_lines_of_the_extraction() -> None:
    assert len(real_visual_lines()) == 5


def test_development_and_held_out_lines_do_not_overlap() -> None:
    assert not set(read_lines(DEVELOPMENT)) & set(read_lines(HELD_OUT))


@pytest.fixture(scope="module")
def held_out() -> Benchmark:
    return run_benchmark(HELD_OUT)


@pytest.fixture(scope="module")
def development() -> Benchmark:
    return run_benchmark(DEVELOPMENT)


def test_held_out_false_positive_rate_meets_the_acceptance_limit(held_out: Benchmark) -> None:
    assert len(held_out.lines) >= MINIMUM_CLEAN_LINES
    assert held_out.total.false_positive_rate is not None
    assert held_out.total.false_positive_rate <= ACCEPTED_FALSE_POSITIVE_RATE


def test_the_benchmark_page_shows_the_held_out_numbers(held_out: Benchmark) -> None:
    assert held_out.render() in PAGE.read_text(encoding="utf-8")


def test_the_benchmark_page_shows_the_development_numbers(development: Benchmark) -> None:
    assert development.render() in PAGE.read_text(encoding="utf-8")
