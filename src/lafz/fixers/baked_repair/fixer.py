"""Repair of text whose shaping and visual reordering were baked in by a producer."""

import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from lafz.core.detection import MAX_CONFIDENCE, Detection
from lafz.core.language_pack import LanguagePack
from lafz.core.script import Script
from lafz.fixers.baked_repair.brackets import repair_mirrored_pairs
from lafz.fixers.baked_repair.folding import fold_presentation_forms
from lafz.fixers.baked_repair.order import JoiningFormOrder, LexicalOrder, OrderDetector
from lafz.fixers.baked_repair.reorder import paragraph_direction, reorder_visual_line

FIXER_ID = "baked_repair"
REQUIRED_CAPABILITY = "baked_repair"
LEXICAL_ORDER_CAPABILITY = "lexical_order"
# Characters of bidi class B (UAX #9, rule P1): each ends a paragraph for the reordering, so
# each must end a line here. str.splitlines also splits on form feeds and U+2028, which stay
# inside a paragraph.
PARAGRAPH_SEPARATORS = "\n\r\x1c\x1d\x1e\x85\u2029"
_SEPARATOR_CLASS = re.escape(PARAGRAPH_SEPARATORS)
LINE_PATTERN = re.compile(f"[^{_SEPARATOR_CLASS}]*(?:\r\n|[{_SEPARATOR_CLASS}])?")

# A single letter carries no evidence of order and is the same in every form.
MIN_SCRIPT_LETTERS = 2
# Thresholds validated against the fixture corpus and the round-trip property tests; see
# docs/adr/0008.
PRESENTATION_FORM_THRESHOLD = 0.3
VISUAL_ORDER_THRESHOLD = 0.3
NO_EVIDENCE = 0.0
SURROGATE_CATEGORY = "Cs"


@dataclass(frozen=True, slots=True)
class _LineAssessment:
    script_letters: int
    presentation_form_ratio: float
    visual_order_score: float

    @property
    def is_shaped(self) -> bool:
        return self.presentation_form_ratio >= PRESENTATION_FORM_THRESHOLD

    @property
    def is_visual(self) -> bool:
        return self.visual_order_score >= VISUAL_ORDER_THRESHOLD

    @property
    def confidence(self) -> float:
        return max(self.presentation_form_ratio, self.visual_order_score, NO_EVIDENCE)


class BakedRepairFixer:
    """Restores logical letters and logical order line by line.

    Each line is judged on its own because extractors mix repaired, shaped and reordered
    lines in one document. Reordering runs before folding so that ligatures expand in
    logical order.
    """

    def __init__(self, script: Script, order_detectors: Sequence[OrderDetector]) -> None:
        """Create a fixer.

        Args:
            script: Script whose letters, presentation forms and mirrored pairs are repaired.
            order_detectors: Sources of visual-order evidence, consulted in order until one
                has evidence for a line.
        """
        self._script = script
        self._order_detectors = tuple(order_detectors)

    @property
    def fixer_id(self) -> str:
        """Identifier shared with ``BakedRepairFactory``."""
        return FIXER_ID

    def detect(self, text: str) -> Detection:
        """Return each line's strongest evidence, averaged over the script letters."""
        assessments = [
            assessment
            for line in _lines(text)
            if (assessment := self._assess(line.rstrip(PARAGRAPH_SEPARATORS))) is not None
        ]
        if not assessments:
            return Detection.none("no lines with script letters")
        letters = sum(assessment.script_letters for assessment in assessments)
        weighted = sum(
            assessment.confidence * assessment.script_letters for assessment in assessments
        )
        repairable = sum(assessment.is_shaped for assessment in assessments)
        reason = (
            f"{repairable} of {len(assessments)} lines with script letters carry presentation forms"
        )
        return Detection(min(weighted / letters, MAX_CONFIDENCE), reason)

    def fix(self, text: str) -> str:
        """Return ``text`` with every line that needs repair restored, keeping line endings."""
        return "".join(self._fix_line(line) for line in _lines(text))

    def _fix_line(self, line: str) -> str:
        body = line.rstrip(PARAGRAPH_SEPARATORS)
        ending = line[len(body) :]
        assessment = self._assess(body)
        if assessment is None or not assessment.is_shaped:
            return line
        repaired = body
        if assessment.is_visual:
            direction = paragraph_direction(repaired, self._script)
            repaired = reorder_visual_line(repaired, direction)
        repaired = fold_presentation_forms(repaired, self._script)
        return repair_mirrored_pairs(repaired, self._script.mirrored_pairs) + ending

    def _assess(self, line: str) -> _LineAssessment | None:
        # python-bidi encodes text as UTF-8, which cannot carry lone surrogates. They only come
        # from text decoded with errors="surrogateescape", so such lines are left as they are.
        if any(unicodedata.category(char) == SURROGATE_CATEGORY for char in line):
            return None
        letters = [
            char
            for char in line
            if self._script.is_script_letter(char) and not self._script.is_word_ligature(char)
        ]
        if len(letters) < MIN_SCRIPT_LETTERS:
            return None
        presentation_forms = sum(self._script.is_presentation_form(char) for char in letters)
        ratio = presentation_forms / len(letters)
        # Order evidence is only trusted on lines that presentation forms show to be baked:
        # lexical evidence misreads common clean phrases as reversed with full confidence.
        shaped = ratio >= PRESENTATION_FORM_THRESHOLD
        return _LineAssessment(
            script_letters=len(letters),
            presentation_form_ratio=ratio,
            visual_order_score=self._visual_order_score(line) if shaped else NO_EVIDENCE,
        )

    def _visual_order_score(self, line: str) -> float:
        for detector in self._order_detectors:
            score = detector.score(line)
            if score is not None:
                return score
        return NO_EVIDENCE


class BakedRepairFactory:
    """Entry-point factory for ``BakedRepairFixer``."""

    @property
    def fixer_id(self) -> str:
        """Identifier of the fixers this factory creates."""
        return FIXER_ID

    @property
    def required_capabilities(self) -> frozenset[str]:
        """Pack capability that declares the script data the fixer relies on."""
        return frozenset({REQUIRED_CAPABILITY})

    def create(self, pack: LanguagePack) -> BakedRepairFixer:
        """Return a fixer for the script of ``pack``."""
        detectors: list[OrderDetector] = [JoiningFormOrder(pack.script)]
        if pack.supports(frozenset({LEXICAL_ORDER_CAPABILITY})):
            detectors.append(LexicalOrder(pack.script))
        return BakedRepairFixer(pack.script, detectors)


def _lines(text: str) -> Iterator[str]:
    return (line for line in LINE_PATTERN.findall(text) if line)
