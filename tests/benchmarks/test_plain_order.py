from pathlib import Path

import pytest

from tests.benchmarks.plain_order import (
    CONFIRMATION,
    DEVELOPMENT,
    HELD_OUT,
    Benchmark,
    RealResult,
    Tally,
    arabic_fixer,
    composition,
    evaluate,
    evaluate_real,
    length_label,
    read_lines,
    real_visual_lines,
    render_real,
    render_table,
    run_benchmark,
    run_real,
)

PAGE = Path(__file__).parents[2] / "docs" / "benchmarks" / "plain-order-repair.md"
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
    tally = Tally("row", clean=200, false_positives=1, visual=100, restored=49, wrong=1)
    assert tally.false_positive_rate == pytest.approx(0.005)
    assert tally.recall == pytest.approx(0.49)
    assert tally.precision == pytest.approx(49 / 51)


def test_a_clean_line_and_its_visual_version_are_both_repaired() -> None:
    tallies = evaluate([SALAM], arabic_fixer())
    assert [tally.label for tally in tallies] == ["2-3 words", "All lines"]
    total = tallies[-1]
    assert (total.clean, total.visual, total.false_positives, total.wrong) == (1, 1, 0, 0)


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
    table = render_table([Tally("All lines", clean=4, visual=4, restored=2, wrong=1)])
    assert table.splitlines()[-1] == (
        "| All lines | 4 | 0 | 0.00 % | 4 | 2 | 1 | 50.00 % | 66.67 % |"
    )


def test_real_lines_count_changes_and_restored_sentences() -> None:
    result = evaluate_real([SALAM[::-1], "x"], [SALAM], arabic_fixer())
    assert result == RealResult(lines=2, changed=0, sentences=0)
    assert render_real(result).splitlines()[-1] == "| 2 | 0 | 0 |"


def test_the_real_visual_lines_are_the_arabic_lines_of_the_extraction() -> None:
    assert len(real_visual_lines()) == 5


def test_the_line_sets_do_not_overlap() -> None:
    development, held_out = set(read_lines(DEVELOPMENT)), set(read_lines(HELD_OUT))
    confirmation = set(read_lines(CONFIRMATION))
    assert not development & held_out
    assert not (development | held_out) & confirmation


@pytest.fixture(scope="module")
def held_out() -> Benchmark:
    return run_benchmark(HELD_OUT)


@pytest.fixture(scope="module")
def confirmation() -> Benchmark:
    return run_benchmark(CONFIRMATION)


@pytest.fixture(scope="module")
def development() -> Benchmark:
    return run_benchmark(DEVELOPMENT)


def test_held_out_false_positive_rate_meets_the_acceptance_limit(held_out: Benchmark) -> None:
    assert len(held_out.lines) >= MINIMUM_CLEAN_LINES
    assert held_out.total.false_positive_rate is not None
    assert held_out.total.false_positive_rate <= ACCEPTED_FALSE_POSITIVE_RATE


def test_the_benchmark_page_shows_the_held_out_numbers(held_out: Benchmark) -> None:
    assert held_out.render() in PAGE.read_text(encoding="utf-8")


def test_confirmation_false_positive_rate_meets_the_acceptance_limit(
    confirmation: Benchmark,
) -> None:
    assert confirmation.total.false_positive_rate is not None
    assert confirmation.total.false_positive_rate <= ACCEPTED_FALSE_POSITIVE_RATE


def test_the_benchmark_page_shows_the_confirmation_numbers(confirmation: Benchmark) -> None:
    assert confirmation.render() in PAGE.read_text(encoding="utf-8")


def test_the_benchmark_page_shows_the_development_numbers(development: Benchmark) -> None:
    assert development.render() in PAGE.read_text(encoding="utf-8")


def test_the_benchmark_page_shows_the_real_lines() -> None:
    assert render_real(run_real()) in PAGE.read_text(encoding="utf-8")
