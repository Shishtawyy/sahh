"""Test doubles for fixer plugins."""

from dataclasses import dataclass, field

from sahh.core.detection import Detection
from sahh.core.language_pack import LanguagePack
from sahh.core.script import Script, TextDirection

EMPTY_SCRIPT = Script(
    script_id="Test",
    direction=TextDirection.LTR,
    letter_ranges=(),
    presentation_form_ranges=(),
    word_ligature_ranges=(),
    mirrored_pairs=(),
)


def make_pack(*capabilities: str, pack_id: str = "tt") -> LanguagePack:
    return LanguagePack(pack_id, {"en": "Test"}, EMPTY_SCRIPT, frozenset(capabilities))


@dataclass(frozen=True)
class UppercaseFixer:
    """Treats lowercase letters as the defect, with confidence equal to their share."""

    fixer_id: str = "upper"

    def detect(self, text: str) -> Detection:
        letters = [char for char in text if char.isalpha()]
        if not letters:
            return Detection.none("no letters")
        lowercase = sum(char.islower() for char in letters)
        return Detection(lowercase / len(letters), f"{lowercase} lowercase letters")

    def fix(self, text: str) -> str:
        return text.upper()


@dataclass(frozen=True)
class UppercaseFactory:
    fixer_id: str = "upper"
    required_capabilities: frozenset[str] = field(default_factory=lambda: frozenset({"case"}))

    def create(self, pack: LanguagePack) -> UppercaseFixer:
        del pack
        return UppercaseFixer(self.fixer_id)


class FailingFactory:
    """Factory whose construction fails with an error a plugin author did not anticipate."""

    def __init__(self) -> None:
        message = "faulty plugin"
        raise RuntimeError(message)


class FakeClipboard:
    """In-memory clipboard that remembers whether Sahh wrote its content."""

    def __init__(self) -> None:
        self._text: str | None = None
        self._own = False
        self._sequence = 0

    def read_text(self) -> str | None:
        return self._text

    def write_text(self, text: str) -> None:
        self._text = text
        self._own = True
        self._sequence += 1

    def clear(self) -> None:
        self._text = None
        self._own = False
        self._sequence += 1

    def holds_own_text(self) -> bool:
        return self._own

    def sequence_number(self) -> int:
        return self._sequence

    def copy_from_another_application(self, text: str) -> None:
        self._text = text
        self._own = False
        self._sequence += 1
