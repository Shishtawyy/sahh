"""Test doubles for fixer plugins."""

from collections.abc import Callable
from dataclasses import dataclass, field

from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
from sahh.core.detection import Detection
from sahh.core.language_pack import LanguagePack
from sahh.core.ports import RepairNotice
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


class FakeClipboardWatcher:
    """Watcher that reports a change when a test calls ``emit``."""

    def __init__(self) -> None:
        self.on_change: Callable[[], None] | None = None
        self.stopped = 0

    def start(self, on_change: Callable[[], None]) -> None:
        self.on_change = on_change

    def stop(self) -> None:
        self.on_change = None
        self.stopped += 1

    def emit(self) -> None:
        assert self.on_change is not None, "the watcher was not started"
        self.on_change()


@dataclass
class ShownPrompt:
    kind: str
    notice: RepairNotice
    action: Callable[[], None]


@dataclass
class FakeRepairPrompt:
    """Prompt that remembers what it showed; ``current`` is ``None`` once dismissed."""

    shown: list[ShownPrompt] = field(default_factory=list)
    current: ShownPrompt | None = None

    def offer_fix(self, notice: RepairNotice, on_fix: Callable[[], None]) -> None:
        self._show(ShownPrompt("fix", notice, on_fix))

    def offer_undo(self, notice: RepairNotice, on_undo: Callable[[], None]) -> None:
        self._show(ShownPrompt("undo", notice, on_undo))

    def dismiss(self) -> None:
        self.current = None

    def click(self) -> None:
        """Press the prompt's button, as the view does: the prompt closes first."""
        assert self.current is not None, "no prompt is shown"
        action = self.current.action
        self.current = None
        action()

    def _show(self, prompt: ShownPrompt) -> None:
        self.shown.append(prompt)
        self.current = prompt


class FakeStartupRegistry:
    """In-memory startup entry that records every write."""

    def __init__(self, stored: str | None = None, error: Exception | None = None) -> None:
        self.stored = stored
        self.error = error
        self.writes: list[str | None] = []

    def command(self) -> str | None:
        return self.stored

    def set_command(self, command: str) -> None:
        self._fail_if_asked()
        self.stored = command
        self.writes.append(command)

    def remove(self) -> None:
        self._fail_if_asked()
        self.stored = None
        self.writes.append(None)

    def _fail_if_asked(self) -> None:
        if self.error is not None:
            raise self.error


@dataclass
class FakeInputBox:
    """In-memory ``InputBox`` double recording open calls and simulating submit or cancel."""

    is_open: bool = False
    open_calls: int = 0
    close_calls: int = 0
    _on_submit: Callable[[str], None] | None = None
    _on_cancel: Callable[[], None] | None = None

    def open(
        self,
        on_submit: Callable[[str], None],
        on_cancel: Callable[[], None],
    ) -> None:
        self.open_calls += 1
        self.is_open = True
        self._on_submit = on_submit
        self._on_cancel = on_cancel

    def close(self) -> None:
        self.close_calls += 1
        self.is_open = False
        self._on_submit = None
        self._on_cancel = None

    def submit(self, text: str) -> None:
        """Close the box first, as the view does, then deliver ``text``."""
        assert self.is_open, "input box is not open"
        assert self._on_submit is not None
        callback = self._on_submit
        self.is_open = False
        self._on_submit = None
        self._on_cancel = None
        callback(text)

    def cancel(self) -> None:
        """Close the box first, as the view does, then signal cancellation."""
        assert self.is_open, "input box is not open"
        assert self._on_cancel is not None
        callback = self._on_cancel
        self.is_open = False
        self._on_submit = None
        self._on_cancel = None
        callback()
