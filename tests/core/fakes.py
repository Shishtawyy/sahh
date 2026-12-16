"""Test doubles for fixer plugins."""

from dataclasses import dataclass, field

from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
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


TEXT_FORMAT_ID = 13
TEXT_ENCODING = "utf-16-le"


def text_entry(text: str) -> ClipboardEntry:
    return ClipboardEntry(TEXT_FORMAT_ID, None, text.encode(TEXT_ENCODING))


class FakeClipboard:
    """In-memory clipboard that remembers whether Sahh wrote its content.

    Besides the text it holds other formats as opaque entries, such as an image or a file list.
    """

    def __init__(self) -> None:
        self._text: str | None = None
        self._other_formats: tuple[ClipboardEntry, ...] = ()
        self._own = False
        self._sequence = 0

    def read_text(self) -> str | None:
        return self._text

    def write_text(self, text: str) -> None:
        self._text = text
        self._other_formats = ()
        self._own = True
        self._sequence += 1

    def clear(self) -> None:
        self._text = None
        self._other_formats = ()
        self._own = False
        self._sequence += 1

    def snapshot(self) -> ClipboardSnapshot:
        text = () if self._text is None else (text_entry(self._text),)
        return ClipboardSnapshot(text + self._other_formats)

    def restore(self, snapshot: ClipboardSnapshot) -> None:
        if snapshot.is_empty:
            self.clear()
            return
        self._put(snapshot.entries)
        self._own = True

    def holds_own_text(self) -> bool:
        return self._own

    def sequence_number(self) -> int:
        return self._sequence

    def copy_from_another_application(self, text: str) -> None:
        self._text = text
        self._other_formats = ()
        self._own = False
        self._sequence += 1

    def copy_formats_from_another_application(self, *entries: ClipboardEntry) -> None:
        self._put(entries)
        self._own = False

    def _put(self, entries: tuple[ClipboardEntry, ...]) -> None:
        text = next((entry for entry in entries if entry.format_id == TEXT_FORMAT_ID), None)
        self._text = None if text is None else text.data.decode(TEXT_ENCODING)
        self._other_formats = tuple(entry for entry in entries if entry is not text)
        self._sequence += 1
