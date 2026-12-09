"""Repair of text whose shaping and visual reordering were baked in by a producer."""

import unicodedata
from dataclasses import dataclass

from sahh.core.detection import MAX_CONFIDENCE, Detection
from sahh.core.language_pack import LanguagePack
from sahh.core.script import Script, TextDirection
from sahh.fixers.baked_repair.folding import fold_presentation_forms
from sahh.fixers.baked_repair.order import JoiningFormOrder, OrderDetector
from sahh.fixers.baked_repair.plain_order import (
    PLAIN_VISUAL_ORDER_THRESHOLD,
    NgramOrder,
    visual_order_probability,
)
from sahh.fixers.baked_repair.reorder import paragraph_direction, reorder_visual_line
from sahh.fixers.common.bidi import reorder_and_mirror, reorder_for_display
from sahh.fixers.common.brackets import pairs_are_balanced, repair_mirrored_pairs
from sahh.fixers.common.lines import split_line_ending, split_lines

FIXER_ID = "baked_repair"
REQUIRED_CAPABILITY = "baked_repair"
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
    plain_visual_probability: float | None = None

    @property
    def is_shaped(self) -> bool:
        return self.presentation_form_ratio >= PRESENTATION_FORM_THRESHOLD

    @property
    def is_visual(self) -> bool:
        return self.visual_order_score >= VISUAL_ORDER_THRESHOLD

    @property
    def is_plain_visual(self) -> bool:
        return self.plain_visual_probability is not None

    @property
    def confidence(self) -> float:
        plain = self.plain_visual_probability or NO_EVIDENCE
        return max(self.presentation_form_ratio, self.visual_order_score, plain, NO_EVIDENCE)


class BakedRepairFixer:
    """Restores logical letters and logical order line by line.

    Each line is judged on its own because extractors mix repaired, shaped and reordered
    lines in one document. Reordering runs before folding so that ligatures expand in
    logical order.
    """

    def __init__(
        self,
        script: Script,
        order_detector: OrderDetector,
        plain_order_detector: OrderDetector | None = None,
    ) -> None:
        """Create a fixer.

        Args:
            script: Script whose letters, presentation forms and mirrored pairs are repaired.
            order_detector: Source of visual-order evidence for lines with presentation forms.
            plain_order_detector: Source of visual-order evidence for lines without
                presentation forms; without one, such lines are never reordered.
        """
        self._script = script
        self._order_detector = order_detector
        self._plain_order_detector = plain_order_detector

    @property
    def fixer_id(self) -> str:
        """Identifier shared with ``BakedRepairFactory``."""
        return FIXER_ID

    def detect(self, text: str) -> Detection:
        """Return each line's strongest evidence, averaged over the script letters."""
        assessments = [
            assessment
            for line in split_lines(text)
            if (assessment := self._assess(split_line_ending(line)[0])) is not None
        ]
        if not assessments:
            return Detection.none("no lines with script letters")
        letters = sum(assessment.script_letters for assessment in assessments)
        weighted = sum(
            assessment.confidence * assessment.script_letters for assessment in assessments
        )
        shaped = sum(assessment.is_shaped for assessment in assessments)
        plain = sum(assessment.is_plain_visual for assessment in assessments)
        reason = (
            f"{shaped} of {len(assessments)} lines with script letters carry presentation forms"
        )
        if plain:
            reason += f"; {plain} of {len(assessments)} hold base letters in visual order"
        return Detection(min(weighted / letters, MAX_CONFIDENCE), reason)

    def fix(self, text: str) -> str:
        """Return ``text`` with every line that needs repair restored, keeping line endings."""
        return "".join(self._fix_line(line) for line in split_lines(text))

    def _fix_line(self, line: str) -> str:
        body, ending = split_line_ending(line)
        assessment = self._assess(body)
        if assessment is None:
            return line
        if assessment.is_plain_visual:
            return (self._reorder_plain(body) or body) + ending
        if not assessment.is_shaped:
            return line
        repaired = body
        if assessment.is_visual:
            direction = paragraph_direction(repaired, self._script)
            repaired = reorder_visual_line(repaired, direction)
        repaired = fold_presentation_forms(repaired, self._script)
        return repair_mirrored_pairs(repaired, self._script.mirrored_pairs) + ending

    def _reorder_plain(self, line: str) -> str | None:
        # Base letters carry no joining evidence of the paragraph direction, so a repair is
        # kept only if laying it out as a producer does, UAX #9 with the direction taken from
        # the repaired text, gives the line back. Otherwise the direction was guessed wrong
        # and the result would not be the text the producer started from.
        guessed = paragraph_direction(line, self._script)
        repaired = self._repair_plain(line, guessed)
        if reorder_for_display(repaired) == line:
            return repaired
        # Producers that mirror brackets (rule L4) lay out text that no plain layout gives
        # back. A line that some direction does give back plainly came from a plain producer,
        # and a mirrored reading of it would invert the wrong layout. Brackets that do not
        # balance within the line, as in fragments of markup, leave the two readings
        # indistinguishable.
        pairs = self._script.mirrored_pairs
        if (
            not pairs_are_balanced(repaired, pairs)
            or reorder_and_mirror(repaired, pairs) != line
            or any(
                reorder_for_display(self._repair_plain(line, direction)) == line
                for direction in TextDirection
                if direction is not guessed
            )
        ):
            return None
        return repaired

    def _repair_plain(self, line: str, direction: TextDirection) -> str:
        reordered = reorder_visual_line(line, direction)
        return repair_mirrored_pairs(reordered, self._script.mirrored_pairs)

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
        # Joining-form evidence is only sought on lines that presentation forms show to be
        # baked. Lines with none rely on the letter-order model alone; a line mixing a few
        # forms with base letters gets neither, since its damage is of another kind.
        shaped = ratio >= PRESENTATION_FORM_THRESHOLD
        return _LineAssessment(
            script_letters=len(letters),
            presentation_form_ratio=ratio,
            visual_order_score=self._visual_order_score(line) if shaped else NO_EVIDENCE,
            plain_visual_probability=(
                self._plain_visual_probability(line) if presentation_forms == 0 else None
            ),
        )

    def _visual_order_score(self, line: str) -> float:
        score = self._order_detector.score(line)
        return NO_EVIDENCE if score is None else score

    def _plain_visual_probability(self, line: str) -> float | None:
        # Below the threshold a plain line is treated as clean and gives no evidence at all,
        # so the policy gate is never asked about text the fixer would leave unchanged.
        if self._plain_order_detector is None:
            return None
        score = self._plain_order_detector.score(line)
        probability = None if score is None else visual_order_probability(score)
        if probability is None or probability < PLAIN_VISUAL_ORDER_THRESHOLD:
            return None
        return None if self._reorder_plain(line) is None else probability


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
        plain = None if pack.letter_order is None else NgramOrder(pack.script, pack.letter_order)
        return BakedRepairFixer(pack.script, JoiningFormOrder(pack.script), plain)
