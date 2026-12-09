"""Benchmark of the repair of plain lines in visual order, on clean text and on visual text.

Usage:
    uv run python -m tests.benchmarks.plain_order [held-out | confirmation | development | real]

The shipped fixer of the Arabic pack runs on every clean line as it is, and on its visual
version, the order a PDF generator draws it in, when reordering changes it. A clean line the
fixer changes is a false positive. A visual line is restored when the fixer returns exactly the
clean line, and repaired wrongly when it returns anything else but the visual line itself.
Lines extracted in visual order from the document fixtures are reported apart, as they have no
clean counterpart.
"""

import argparse
import re
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sahh.core.fixer import Fixer
from sahh.core.pack_registry import LanguagePackRegistry, entry_point_pack_sources
from sahh.fixers.baked_repair import BakedRepairFactory
from sahh.fixers.common.bidi import reorder_for_display

DATA = Path(__file__).parent / "data"
DEVELOPMENT = (
    DATA / "development" / "firefox.txt",
    DATA / "development" / "django.txt",
    DATA / "development" / "pud.txt",
)
HELD_OUT = (DATA / "held-out" / "chromium.txt",)
CONFIRMATION = (DATA / "confirmation" / "android.txt",)
SETS = {"held-out": HELD_OUT, "confirmation": CONFIRMATION, "development": DEVELOPMENT}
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
    restored: int = 0
    wrong: int = 0
    changed_clean_lines: list[str] = field(default_factory=list)

    @property
    def false_positive_rate(self) -> float | None:
        return self.false_positives / self.clean if self.clean else None

    @property
    def recall(self) -> float | None:
        return self.restored / self.visual if self.visual else None

    @property
    def precision(self) -> float | None:
        changed = self.restored + self.wrong + self.false_positives
        return self.restored / changed if changed else None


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


def evaluate(lines: Iterable[str], fixer: Fixer) -> list[Tally]:
    """Return a tally for each length bucket, followed by the total."""
    tallies: dict[str, Tally] = {}
    total = Tally("All lines")
    for line in lines:
        label = length_label(len(line.split()))
        tally = tallies.setdefault(label, Tally(label))
        changed = fixer.fix(line) != line
        visual = reorder_for_display(line)
        repaired = fixer.fix(visual) if visual != line else visual
        for row in (tally, total):
            row.clean += 1
            row.false_positives += changed
            if visual != line:
                row.visual += 1
                row.restored += repaired == line
                row.wrong += repaired not in {line, visual}
        if changed:
            total.changed_clean_lines.append(line)
    ordered = [tallies[label] for label in map(_bucket_label, LENGTH_BUCKETS) if label in tallies]
    return [*ordered, total]


@dataclass(frozen=True)
class RealResult:
    """Outcome of the repair of the lines extracted in visual order."""

    lines: int
    changed: int
    sentences: int


def evaluate_real(lines: Sequence[str], sentences: Iterable[str], fixer: Fixer) -> RealResult:
    """Count the extracted ``lines`` the fixer changes and those it turns into ``sentences``."""
    repaired = [fixer.fix(line) for line in lines]
    known = set(sentences)
    return RealResult(
        lines=len(lines),
        changed=sum(output != line for output, line in zip(repaired, lines, strict=True)),
        sentences=sum(output in known for output in repaired),
    )


def _bucket_label(bucket: tuple[int, int | None]) -> str:
    return length_label(bucket[0])


def source_sentences() -> list[str]:
    """Return the sentences the document fixtures were made from."""
    return (DOCUMENTS / "source.txt").read_text(encoding="utf-8").splitlines()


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


def arabic_fixer() -> Fixer:
    """Return the baked-text fixer of the built-in Arabic pack."""
    pack = LanguagePackRegistry.load(entry_point_pack_sources()).get("ar")
    if pack.letter_order is None:
        message = "the Arabic pack has no letter-order model"
        raise LookupError(message)
    return BakedRepairFactory().create(pack)


def render_table(tallies: Sequence[Tally]) -> str:
    """Return the tallies as a Markdown table."""
    lines = [
        "| Lines | Clean | Changed | False-positive rate | Visual | Restored | Wrong | Recall "
        "| Precision |",
        "|---|--:|--:|--:|--:|--:|--:|--:|--:|",
    ]
    lines.extend(
        f"| {tally.label} | {tally.clean:,} | {tally.false_positives:,} "
        f"| {_percent(tally.false_positive_rate)} | {tally.visual:,} | {tally.restored:,} "
        f"| {tally.wrong:,} | {_percent(tally.recall)} | {_percent(tally.precision)} |"
        for tally in tallies
    )
    return "\n".join(lines)


def render_real(result: RealResult) -> str:
    """Return the outcome on the lines extracted in visual order as a Markdown table."""
    return "\n".join(
        [
            "| Lines extracted in visual order | Changed | Equal to a source sentence |",
            "|--:|--:|--:|",
            f"| {result.lines} | {result.changed} | {result.sentences} |",
        ]
    )


def render_composition(counts: dict[str, int]) -> str:
    """Return the composition of a line set as a Markdown table."""
    rows = [f"| {name} | {count:,} |" for name, count in counts.items()]
    return "\n".join(["| Clean lines | Count |", "|---|--:|", *rows])


def _percent(value: float | None) -> str:
    return "n/a" if value is None else f"{PERCENT * value:.2f} %"


@dataclass(frozen=True)
class Benchmark:
    """Clean lines of one set and the tallies of their repair."""

    lines: list[str]
    by_length: list[Tally]
    total: Tally

    def render(self) -> str:
        """Return the composition and results tables as Markdown."""
        tallies = [*self.by_length, self.total]
        return f"{render_composition(composition(self.lines))}\n\n{render_table(tallies)}\n"


def run_benchmark(paths: Sequence[Path]) -> Benchmark:
    """Repair the clean lines in ``paths`` and their visual versions with the shipped fixer."""
    lines = read_lines(paths)
    *by_length, total = evaluate(lines, arabic_fixer())
    return Benchmark(lines, by_length, total)


def run_real() -> RealResult:
    """Repair the lines extracted in visual order with the shipped fixer."""
    return evaluate_real(real_visual_lines(), source_sentences(), arabic_fixer())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("set", nargs="?", default="held-out", choices=[*SETS, "real"])
    arguments = parser.parse_args()
    if arguments.set == "real":
        sys.stdout.write(render_real(run_real()) + "\n")
    else:
        sys.stdout.write(run_benchmark(SETS[arguments.set]).render())


if __name__ == "__main__":
    main()
