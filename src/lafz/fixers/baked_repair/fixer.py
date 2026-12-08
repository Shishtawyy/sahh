"""Repair of text whose shaping and visual reordering were baked in by a producer."""

from collections.abc import Sequence
from dataclasses import dataclass

from lafz.core.detection import Detection
from lafz.core.language_pack import LanguagePack
from lafz.core.script import Script
from lafz.fixers.baked_repair.brackets import repair_mirrored_pairs
from lafz.fixers.baked_repair.folding import fold_presentation_forms
from lafz.fixers.baked_repair.order import JoiningFormOrder, LexicalOrder, OrderDetector
from lafz.fixers.baked_repair.reorder import reorder_visual_line

FIXER_ID = "baked_repair"
REQUIRED_CAPABILITY = "baked_repair"

# A single letter carries no evidence of order and is the same in every form.
MIN_SCRIPT_LETTERS = 2
# Thresholds validated against the fixture corpus and the round-trip property tests; see
# docs/adr/0008.
PRESENTATION_FORM_THRESHOLD = 0.3
VISUAL_ORDER_THRESHOLD = 0.3
NO_EVIDENCE = 0.0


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
    def needs_repair(self) -> bool:
        return self.is_shaped or self.is_visual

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
        """Return the share of script letters that sit on lines needing repair."""
        assessments = [
            assessment
            for line in text.splitlines()
            if (assessment := self._assess(line)) is not None
        ]
        if not assessments:
            return Detection.none("no lines with script letters")
        letters = sum(assessment.script_letters for assessment in assessments)
        weighted = sum(
            assessment.confidence * assessment.script_letters for assessment in assessments
        )
        repairable = sum(assessment.needs_repair for assessment in assessments)
        reason = (
            f"{repairable} of {len(assessments)} lines with script letters show "
            "presentation forms or visual order"
        )
        return Detection(min(weighted / letters, 1.0), reason)

    def fix(self, text: str) -> str:
        """Return ``text`` with every line that needs repair restored, keeping line endings."""
        return "".join(self._fix_line(line) for line in text.splitlines(keepends=True))

    def _fix_line(self, line: str) -> str:
        body = line.splitlines()[0]
        ending = line[len(body) :]
        assessment = self._assess(body)
        if assessment is None or not assessment.needs_repair:
            return line
        repaired = body
        if assessment.is_visual:
            repaired = reorder_visual_line(repaired, self._script.direction)
        if assessment.is_shaped:
            repaired = fold_presentation_forms(repaired, self._script)
        return repair_mirrored_pairs(repaired, self._script.mirrored_pairs) + ending

    def _assess(self, line: str) -> _LineAssessment | None:
        letters = [char for char in line if self._script.is_script_letter(char)]
        if len(letters) < MIN_SCRIPT_LETTERS:
            return None
        presentation_forms = sum(self._script.is_presentation_form(char) for char in letters)
        return _LineAssessment(
            script_letters=len(letters),
            presentation_form_ratio=presentation_forms / len(letters),
            visual_order_score=self._visual_order_score(line),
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
        detectors = (JoiningFormOrder(pack.script), LexicalOrder(pack.script))
        return BakedRepairFixer(pack.script, detectors)
