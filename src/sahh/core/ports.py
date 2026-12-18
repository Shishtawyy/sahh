"""Interfaces the core expects from platform adapters and the user interface."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from sahh.core.clipboard_snapshot import ClipboardSnapshot
from sahh.core.hotkey import Hotkey
from sahh.core.layout import KeyboardLayout
from sahh.core.settings import AppSettings


@runtime_checkable
class ClipboardBackend(Protocol):
    """Access to the text and the full content of the system clipboard."""

    def read_text(self) -> str | None:
        """Return the clipboard text, or ``None`` if the clipboard holds no text.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be read.
        """
        ...

    def write_text(self, text: str) -> None:
        """Replace the clipboard content with ``text``, tagged as written by Sahh.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be written.
        """
        ...

    def clear(self) -> None:
        """Empty the clipboard so a subsequent copy can detect an empty selection.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be emptied.
        """
        ...

    def snapshot(self) -> ClipboardSnapshot:
        """Return a copy of every format the clipboard holds, empty if it holds none.

        Formats that cannot be copied are left out, and a very large clipboard is reduced to
        its text formats, so the snapshot may hold less than the clipboard.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be read; ``ClipboardHeldError``
                when another application keeps it open.
        """
        ...

    def restore(self, snapshot: ClipboardSnapshot) -> None:
        """Replace the clipboard content with ``snapshot``, tagged as written by Sahh.

        An empty snapshot empties the clipboard.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be written; ``ClipboardHeldError``
                when another application keeps it open.
        """
        ...

    def holds_own_text(self) -> bool:
        """Return whether the current clipboard content was written by Sahh.

        Tagged content is never inspected again, so a fix cannot trigger another one.
        """
        ...

    def sequence_number(self) -> int:
        """Return the operating system's clipboard change counter without opening the clipboard."""
        ...


@runtime_checkable
class ClipboardWatcher(Protocol):
    """Notification of clipboard changes as they happen, without polling."""

    def start(self, on_change: Callable[[], None]) -> None:
        """Call ``on_change`` on the user interface thread after each clipboard change.

        Content its source marks as private, such as a password manager's, is not reported.

        Raises:
            ClipboardUnavailableError: If the operating system refuses to report changes.
        """
        ...

    def stop(self) -> None:
        """Stop reporting changes; stopping a watcher that is not running does nothing."""
        ...


@dataclass(frozen=True, slots=True)
class RepairNotice:
    """What a clipboard repair prompt may show: never the clipboard content (docs/adr/0006).

    Attributes:
        fixer_id: Identifier of the fixer that found the defect.
        confidence: Detection confidence in ``[0, 1]``.
        reason: The detection's human-readable summary of the evidence.
        length: Number of characters of the copied text.
    """

    fixer_id: str
    confidence: float
    reason: str
    length: int


@runtime_checkable
class RepairPrompt(Protocol):
    """Small prompt near the tray that offers a clipboard repair or its undo.

    The prompt never takes focus and expires on its own; expiry and dismissal have no side
    effects. At most one prompt is shown, and a new one replaces the previous one.
    """

    def offer_fix(self, notice: RepairNotice, on_fix: Callable[[], None]) -> None:
        """Offer to repair the clipboard; call ``on_fix`` if the user accepts."""
        ...

    def offer_undo(self, notice: RepairNotice, on_undo: Callable[[], None]) -> None:
        """Report a repair of the clipboard; call ``on_undo`` if the user asks to undo it."""
        ...

    def dismiss(self) -> None:
        """Close the prompt if one is shown, without calling its callback."""
        ...


@runtime_checkable
class HotkeyBackend(Protocol):
    """System-wide hotkeys."""

    def register(self, hotkey: Hotkey, callback: Callable[[], None]) -> None:
        """Call ``callback`` whenever ``hotkey`` is pressed, in any application.

        Raises:
            HotkeyRegistrationError: If the hotkey is taken or already registered.
        """
        ...

    def unregister(self, hotkey: Hotkey) -> None:
        """Release ``hotkey``; releasing an unregistered hotkey does nothing."""
        ...


@runtime_checkable
class InputInjector(Protocol):
    """Synthesized keyboard input to the focused window."""

    def copy(self) -> None:
        """Send the copy shortcut, so the focused window copies its selection.

        Raises:
            InputInjectionError: If the input does not reach the window.
        """
        ...

    def paste(self) -> None:
        """Send the paste shortcut, so the focused window pastes the clipboard.

        Raises:
            InputInjectionError: If the input does not reach the window.
        """
        ...


@runtime_checkable
class KeyStateReader(Protocol):
    """Physical state of the keys that make up a hotkey."""

    def held_keys(self, hotkey: Hotkey) -> tuple[str, ...]:
        """Return the names of the keys of ``hotkey`` that are physically held down now."""
        ...


@runtime_checkable
class LayoutProvider(Protocol):
    """Keyboard layouts installed and active in the operating system."""

    def installed_layout_ids(self) -> tuple[str, ...]:
        """Return system layout identifiers installed in the current session, in OS order."""
        ...

    def active_layout_id(self) -> str | None:
        """Return the system layout identifier active in the foreground window, if known."""
        ...


@runtime_checkable
class LayoutSwitcher(Protocol):
    """Changes the keyboard layout of the foreground window."""

    def activate(self, system_layout_id: str) -> bool:
        """Request ``system_layout_id`` in the foreground window; return whether it was sent."""
        ...


@runtime_checkable
class FocusTracker(Protocol):
    """Remembers and restores the foreground window around transient Sahh popups."""

    def capture_focus(self) -> int | None:
        """Return the active foreground window handle, or ``None`` if none is focused."""
        ...

    def restore_focus(self, window: int) -> bool:
        """Activate ``window`` and return whether focus was restored."""
        ...


@runtime_checkable
class TargetLayoutPicker(Protocol):
    """Interactive selector shown when more than two usable layouts are installed."""

    def choose_target(self, candidates: Sequence[KeyboardLayout]) -> KeyboardLayout | None:
        """Present ``candidates`` in order and return the chosen layout, or ``None`` on cancel."""
        ...


@runtime_checkable
class InputBox(Protocol):
    """Always-on-top text box near the cursor for typing text to pre-shape and paste."""

    def open(
        self,
        on_submit: Callable[[str], None],
        on_cancel: Callable[[], None],
    ) -> None:
        """Open an empty input box or focus the existing one; call one callback on close."""
        ...

    def close(self) -> None:
        """Close the input box if open, without calling ``on_submit`` or ``on_cancel``."""
        ...


@runtime_checkable
class Notifier(Protocol):
    """Non-intrusive desktop notifications shown from the system tray."""

    def notify(self, title: str, message: str) -> None:
        """Display ``message`` under ``title``."""
        ...


@runtime_checkable
class SettingsStore(Protocol):
    """Persistence for user-configurable desktop settings."""

    def load(self) -> AppSettings:
        """Return saved settings, falling back to defaults when missing or invalid."""
        ...

    def save(self, settings: AppSettings) -> None:
        """Persist ``settings``."""
        ...


@runtime_checkable
class StartupRegistry(Protocol):
    """The per-user entry that starts the application when the user signs in."""

    def command(self) -> str | None:
        """Return the stored command line, or ``None`` if there is no entry.

        Raises:
            StartupRegistrationError: If the entry cannot be read.
        """
        ...

    def set_command(self, command: str) -> None:
        """Create or replace the entry so that it runs ``command``.

        Raises:
            StartupRegistrationError: If the entry cannot be written.
        """
        ...

    def remove(self) -> None:
        """Delete the entry; nothing happens if there is none.

        Raises:
            StartupRegistrationError: If the entry cannot be deleted.
        """
        ...


@runtime_checkable
class UrlOpener(Protocol):
    """Hands an address to the user's default browser; the application requests nothing itself."""

    def open_url(self, url: str) -> bool:
        """Open ``url`` in the default browser; return whether the system accepted it."""
        ...
