"""Benchmark of plain-order detection on clean lines and on lines in visual order.

Usage:
    uv run python -m tests.benchmarks.plain_order [--development]

Every clean line is scored as it is, and its visual version, the order a PDF generator draws
it in, is scored when reordering changes it. Clean lines flagged at the shipped threshold are
false positives; visual lines flagged are detections. The real row holds lines extracted in
visual order from the document fixtures, which have no clean counterpart.
"""

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sahh.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources
from sahh.fixers.baked_repair.plain_order import PLAIN_VISUAL_ORDER_THRESHOLD, NgramOrder
from sahh.fixers.common.bidi import reorder_for_display

DATA = Path(__file__).parent / "data"
DEVELOPMENT = (
    DATA / "development" / "firefox.txt",
    DATA / "development" / "django.txt",
    DATA / "development" / "pud.txt",
)
HELD_OUT = (DATA / "held-out" / "chromium.txt",)
DOCUMENTS = Path(__file__).parents[1] / "fixtures" / "documents"
REAL_VISUAL = DOCUMENTS / "libreoffice-amiri__pdfminer.txt"
LENGTH_BUCKETS = ((1, 1), (2, 3), (4, 7), (8, None))
LATIN = re.compile("[A-Za-z]")
DIGIT = re.compile(r"\d")
# Arabic harakat, from fathatan to sukun, and the superscript alef.
HARAKAT = re.compile("[\u064b-\u0652\u0670]")
SHORT_LINE_WORDS = 3
PERCENT = 100


@dataclass
class Tally:
    """Counts of one row of the benchmark."""

    label: str
    clean: int = 0
    false_positives: int = 0
    visual: int = 0
    detected: int = 0
    flagged_lines: list[str] = field(default_factory=list)

    @property
    def false_positive_rate(self) -> float | None:
        return self.false_positives / self.clean if self.clean else None

    @property
    def recall(self) -> float | None:
        return self.detected / self.visual if self.visual else None

    @property
    def precision(self) -> float | None:
        flagged = self.detected + self.false_positives
        return self.detected / flagged if flagged else None


def read_lines(paths: Iterable[Path]) -> list[str]:
    """Return the distinct lines of ``paths``."""
    lines = (line for path in paths for line in path.read_text(encoding="utf-8").splitlines())
    return list(dict.fromkeys(line for line in lines if line.strip()))


def length_label(words: int) -> str:
    """Return the label of the length bucket holding a line of ``words`` words."""
    for low, high in LENGTH_BUCKETS:
        if high is None:
            if words >= low:
                return f"{low}+ words"
        elif low <= words <= high:
            return f"{low} word" if low == high else f"{low}-{high} words"
    return "no words"


def evaluate(lines: Iterable[str], detector: NgramOrder, threshold: float) -> list[Tally]:
    """Return a tally for each length bucket, followed by the total."""
    tallies: dict[str, Tally] = {}
    total = Tally("All lines")
    for line in lines:
        label = length_label(len(line.split()))
        tally = tallies.setdefault(label, Tally(label))
        flagged = _flagged(detector, line, threshold)
        visual = reorder_for_display(line)
        for row in (tally, total):
            row.clean += 1
            row.false_positives += flagged
            if visual != line:
                row.visual += 1
                row.detected += _flagged(detector, visual, threshold)
        if flagged:
            total.flagged_lines.append(line)
    ordered = [tallies[label] for label in map(_bucket_label, LENGTH_BUCKETS) if label in tallies]
    return [*ordered, total]


def evaluate_visual(lines: Iterable[str], detector: NgramOrder, threshold: float) -> Tally:
    """Return the tally of lines known to be in visual order."""
    tally = Tally("Extracted in visual order")
    for line in lines:
        tally.visual += 1
        tally.detected += _flagged(detector, line, threshold)
    return tally


def _bucket_label(bucket: tuple[int, int | None]) -> str:
    return length_label(bucket[0])


def _flagged(detector: NgramOrder, line: str, threshold: float) -> bool:
    probability = detector.probability(line)
    return probability is not None and probability >= threshold


def real_visual_lines() -> list[str]:
    """Return the Arabic lines of the extraction whose base letters are in visual order."""
    lines = REAL_VISUAL.read_text(encoding="utf-8").splitlines()
    return [line.strip() for line in lines if any("\u0621" <= char <= "\u064a" for char in line)]


def composition(lines: Sequence[str]) -> dict[str, int]:
    """Return how many ``lines`` are short or hold Latin letters, digits or harakat."""
    return {
        "lines": len(lines),
        f"up to {SHORT_LINE_WORDS} words": sum(
            len(line.split()) <= SHORT_LINE_WORDS for line in lines
        ),
        "with Latin letters": sum(bool(LATIN.search(line)) for line in lines),
        "with digits": sum(bool(DIGIT.search(line)) for line in lines),
        "with harakat": sum(bool(HARAKAT.search(line)) for line in lines),
    }


def arabic_detector() -> NgramOrder:
    """Return the detector of the built-in Arabic pack."""
    pack = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar")
    if pack.letter_order is None:
        message = "the Arabic pack has no letter-order model"
        raise LookupError(message)
    return NgramOrder(pack.script, pack.letter_order)


def render_table(tallies: Sequence[Tally]) -> str:
    """Return the tallies as a Markdown table."""
    lines = [
        "| Lines | Clean | False positives | False-positive rate | Visual | Detected | Recall "
        "| Precision |",
        "|---|--:|--:|--:|--:|--:|--:|--:|",
    ]
    lines.extend(
        f"| {tally.label} | {_count(tally.clean)} | {_count(tally.false_positives)} "
        f"| {_percent(tally.false_positive_rate)} | {tally.visual:,} | {tally.detected:,} "
        f"| {_percent(tally.recall)} | {_percent(tally.precision)} |"
        for tally in tallies
    )
    return "\n".join(lines)


def render_composition(counts: dict[str, int]) -> str:
    """Return the composition of a line set as a Markdown table."""
    rows = [f"| {name} | {count:,} |" for name, count in counts.items()]
    return "\n".join(["| Clean lines | Count |", "|---|--:|", *rows])


def _count(value: int) -> str:
    return f"{value:,}" if value else "0"


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{PERCENT * value:.2f} %"


@dataclass(frozen=True)
class Benchmark:
    """Clean lines of one set and the tallies of their scores."""

    lines: list[str]
    by_length: list[Tally]
    total: Tally
    real: Tally

    def render(self) -> str:
        """Return the composition and results tables as Markdown."""
        tallies = [*self.by_length, self.total, self.real]
        return f"{render_composition(composition(self.lines))}\n\n{render_table(tallies)}\n"


def run_benchmark(
    paths: Sequence[Path], threshold: float = PLAIN_VISUAL_ORDER_THRESHOLD
) -> Benchmark:
    """Score the clean lines in ``paths`` and the real visual lines at ``threshold``."""
    detector = arabic_detector()
    lines = read_lines(paths)
    *by_length, total = evaluate(lines, detector, threshold)
    real = evaluate_visual(real_visual_lines(), detector, threshold)
    return Benchmark(lines, by_length, total, real)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--development", action="store_true", help="score the development set")
    parser.add_argument("--threshold", type=float, default=PLAIN_VISUAL_ORDER_THRESHOLD)
    arguments = parser.parse_args()
    paths = DEVELOPMENT if arguments.development else HELD_OUT
    sys.stdout.write(run_benchmark(paths, arguments.threshold).render())


if __name__ == "__main__":
    main()
