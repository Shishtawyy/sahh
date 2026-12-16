"""Clipboard adapter over the Win32 clipboard and global-memory functions."""

import logging
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

from sahh.adapters.windows.clipboard_formats import (
    CF_UNICODETEXT,
    TEXT_FORMATS,
    format_label,
    is_registered_format,
    unrestorable_name_reason,
    unrestorable_reason,
)
from sahh.core.clipboard_snapshot import ClipboardEntry, ClipboardSnapshot
from sahh.errors import ClipboardHeldError, ClipboardUnavailableError, InvalidRetryPolicyError

GMEM_MOVEABLE = 0x0002
TEXT_ENCODING = "utf-16-le"
# Windows text may hold unpaired surrogates; surrogatepass carries them through unchanged.
ENCODING_ERRORS = "surrogatepass"
TERMINATOR = b"\x00\x00"
CODE_UNIT_SIZE = 2
# Registered clipboard format whose presence marks content Sahh wrote, so that a fix never
# triggers detection again.
OWN_CONTENT_FORMAT = "SahhOrigin"
OWN_CONTENT_MARKER = b"\x01"
# Registered formats that keep content out of Windows clipboard history (Win+V) and the cloud
# clipboard. The first excludes content whatever its data; the other two take a serialized
# DWORD, where zero forbids history or upload. Every intermediate value Sahh writes, the
# conversion it pastes and the content it restores, would otherwise enter history.
HISTORY_EXCLUSION_FORMATS = (
    "ExcludeClipboardContentFromMonitorProcessing",
    "CanIncludeInClipboardHistory",
    "CanUploadToCloudClipboard",
)
DWORD_ZERO = b"\x00\x00\x00\x00"
MEBIBYTE = 1024 * 1024
# Upper bound on the bytes a snapshot holds. A copied spreadsheet range or a large image can run
# to hundreds of megabytes in several formats, which would stall the conversion and the memory of
# a tray process; past the bound only the text is kept.
DEFAULT_SNAPSHOT_LIMIT_BYTES = 64 * MEBIBYTE
DEFAULT_ATTEMPTS = 10
DEFAULT_DELAY_SECONDS = 0.02

logger = logging.getLogger(__name__)


class ClipboardApi(Protocol):
    """The Win32 calls the clipboard adapter needs, with handles and pointers as integers.

    Functions return 0 or ``False`` on failure, as their Win32 counterparts do.
    """

    def create_owner_window(self) -> int:
        """Create the message-only window that owns clipboard content Sahh writes."""
        ...

    def destroy_window(self, window: int) -> bool:
        """DestroyWindow."""
        ...

    def open_clipboard(self, owner: int) -> bool:
        """OpenClipboard."""
        ...

    def close_clipboard(self) -> bool:
        """CloseClipboard."""
        ...

    def empty_clipboard(self) -> bool:
        """EmptyClipboard."""
        ...

    def is_clipboard_format_available(self, format_id: int) -> bool:
        """IsClipboardFormatAvailable."""
        ...

    def get_clipboard_data(self, format_id: int) -> int:
        """GetClipboardData."""
        ...

    def enum_clipboard_formats(self, previous: int) -> int:
        """EnumClipboardFormats: the format after ``previous`` (0 for the first), 0 at the end."""
        ...

    def get_clipboard_format_name(self, format_id: int) -> str | None:
        """GetClipboardFormatNameW; return ``None`` for a format that has no registered name."""
        ...

    def set_clipboard_data(self, format_id: int, handle: int) -> int:
        """SetClipboardData."""
        ...

    def register_clipboard_format(self, name: str) -> int:
        """RegisterClipboardFormatW."""
        ...

    def global_alloc(self, flags: int, size: int) -> int:
        """GlobalAlloc."""
        ...

    def global_lock(self, handle: int) -> int:
        """GlobalLock."""
        ...

    def global_unlock(self, handle: int) -> bool:
        """GlobalUnlock."""
        ...

    def global_free(self, handle: int) -> int:
        """GlobalFree."""
        ...

    def global_size(self, handle: int) -> int:
        """GlobalSize."""
        ...

    def read_memory(self, pointer: int, size: int) -> bytes:
        """Copy ``size`` bytes from ``pointer``."""
        ...

    def write_memory(self, pointer: int, data: bytes) -> None:
        """Copy ``data`` to ``pointer``."""
        ...

    def get_clipboard_sequence_number(self) -> int:
        """GetClipboardSequenceNumber without opening the clipboard."""
        ...

    def get_open_clipboard_window(self) -> int:
        """GetOpenClipboardWindow; return 0 when no window holds the clipboard."""
        ...

    def get_window_process_id(self, window: int) -> int:
        """GetWindowThreadProcessId process identifier for ``window``, or 0."""
        ...


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How often and how long to wait for a clipboard that another application holds open.

    Attributes:
        attempts: Number of times to try opening the clipboard.
        delay: Seconds to wait between attempts.
    """

    attempts: int = DEFAULT_ATTEMPTS
    delay: float = DEFAULT_DELAY_SECONDS

    def __post_init__(self) -> None:
        if self.attempts < 1 or self.delay < 0:
            message = f"retry policy needs an attempt and a non-negative delay, got {self}"
            raise InvalidRetryPolicyError(message)


class WindowsClipboard:
    """Unicode text on the Windows clipboard, with Sahh's own writes tagged."""

    def __init__(
        self,
        api: ClipboardApi,
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
        snapshot_limit_bytes: int = DEFAULT_SNAPSHOT_LIMIT_BYTES,
    ) -> None:
        """Create the adapter and the window that owns its writes.

        Args:
            api: Win32 clipboard functions.
            retry: Waiting policy for a clipboard held by another application.
            sleep: Function that waits the given number of seconds.
            snapshot_limit_bytes: Total size above which a snapshot keeps only text formats.

        Raises:
            ClipboardUnavailableError: If the tag format cannot be registered or the owner
                window cannot be created.
        """
        self._api = api
        self._retry = retry or RetryPolicy()
        self._sleep = sleep
        self._snapshot_limit = snapshot_limit_bytes
        self._own_format = api.register_clipboard_format(OWN_CONTENT_FORMAT)
        if not self._own_format:
            message = f"cannot register the {OWN_CONTENT_FORMAT} clipboard format"
            raise ClipboardUnavailableError(message)
        self._history_formats = self._register_history_formats()
        # A snapshot leaves these out because every restore writes them again.
        self._bookkeeping_formats = frozenset({self._own_format, *self._history_formats.values()})
        # EmptyClipboard on a clipboard opened without an owner window makes SetClipboardData
        # fail, so writes need a window of their own.
        self._owner = api.create_owner_window()
        if not self._owner:
            message = "cannot create the clipboard owner window"
            raise ClipboardUnavailableError(message)

    def read_text(self) -> str | None:
        """Return the clipboard text, or ``None`` if it holds no text.

        Raises:
            ClipboardUnavailableError: If another application keeps the clipboard open or the
                text cannot be read.
        """
        with self._opened():
            if not self._api.is_clipboard_format_available(CF_UNICODETEXT):
                return None
            handle = self._api.get_clipboard_data(CF_UNICODETEXT)
            if not handle:
                return None
            return _decode(self._read_global(handle))

    def write_text(self, text: str) -> None:
        """Replace the clipboard content with ``text``, the Sahh tag and the history exclusions.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be opened, emptied or written.
        """
        with self._opened():
            if not self._api.empty_clipboard():
                message = "the clipboard cannot be emptied"
                raise ClipboardUnavailableError(message)
            encoded = text.encode(TEXT_ENCODING, ENCODING_ERRORS) + TERMINATOR
            if not self._set_data(CF_UNICODETEXT, encoded):
                message = "the clipboard rejected the text"
                raise ClipboardUnavailableError(message)
            self._write_tags()

    def snapshot(self) -> ClipboardSnapshot:
        """Return a copy of the formats on the clipboard that global memory can carry.

        Formats whose data is a GDI handle, formats the system synthesizes from another one
        present and Sahh's own tags are left out; see ``clipboard_formats``. Past the size limit
        only the text formats are kept and the dropped formats are logged.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be opened, ``ClipboardHeldError``
                when another application keeps it open.
        """
        with self._opened():
            formats = self._copyable_formats()
            return ClipboardSnapshot(tuple(self._copy_formats(formats)))

    def restore(self, snapshot: ClipboardSnapshot) -> None:
        """Replace the clipboard content with ``snapshot``, the Sahh tag and the history exclusions.

        All formats are written in one clipboard session, so no other application sees a
        partial restore. Registered formats are looked up by name, as their identifiers differ
        between sessions. An empty snapshot empties the clipboard.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be opened or emptied, or rejects
                every format; ``ClipboardHeldError`` when another application keeps it open.
        """
        if snapshot.is_empty:
            self.clear()
            return
        with self._opened():
            if not self._api.empty_clipboard():
                message = "the clipboard cannot be emptied"
                raise ClipboardUnavailableError(message)
            written = sum(1 for entry in snapshot.entries if self._restore_entry(entry))
            if not written:
                message = "the clipboard rejected every saved format"
                raise ClipboardUnavailableError(message)
            self._write_tags()

    def clear(self) -> None:
        """Empty the clipboard.

        Raises:
            ClipboardUnavailableError: If the clipboard cannot be opened or emptied.
        """
        with self._opened():
            if not self._api.empty_clipboard():
                message = "the clipboard cannot be emptied"
                raise ClipboardUnavailableError(message)

    def holds_own_text(self) -> bool:
        """Return whether the clipboard content carries the Sahh tag."""
        return self._api.is_clipboard_format_available(self._own_format)

    def sequence_number(self) -> int:
        """Return ``GetClipboardSequenceNumber`` without opening the clipboard."""
        return self._api.get_clipboard_sequence_number()

    def close(self) -> None:
        """Destroy the window that owns Sahh's clipboard writes."""
        self._api.destroy_window(self._owner)

    def _write_tags(self) -> None:
        # The content is already in place, so a missing tag costs at most one more detection
        # of Sahh's own output; failing the write would misreport what the clipboard holds.
        if not self._set_data(self._own_format, OWN_CONTENT_MARKER):
            logger.warning("the clipboard content was written untagged")
        for name, format_id in self._history_formats.items():
            if not self._set_data(format_id, DWORD_ZERO):
                logger.warning("the clipboard content was written without the %s format", name)

    def _copyable_formats(self) -> list[int]:
        offered = self._offered_formats()
        present = frozenset(offered)
        copyable: list[int] = []
        for format_id in offered:
            if format_id in self._bookkeeping_formats:
                continue
            name = (
                self._api.get_clipboard_format_name(format_id)
                if is_registered_format(format_id)
                else None
            )
            reason = unrestorable_reason(format_id, present) or unrestorable_name_reason(name)
            if reason is None:
                copyable.append(format_id)
            else:
                logger.debug("not copying %s: %s", format_label(format_id, name), reason)
        return copyable

    def _offered_formats(self) -> list[int]:
        formats: list[int] = []
        format_id = self._api.enum_clipboard_formats(0)
        while format_id:
            formats.append(format_id)
            format_id = self._api.enum_clipboard_formats(format_id)
        return formats

    def _copy_formats(self, formats: list[int]) -> list[ClipboardEntry]:
        copied: list[ClipboardEntry] = []
        total = 0
        for position, format_id in enumerate(formats):
            located = self._locate(format_id)
            if located is None:
                continue
            if format_id not in TEXT_FORMATS and total + located.size > self._snapshot_limit:
                return self._keep_text_only(formats, copied, position)
            entry = self._copy_located(located)
            if entry is not None:
                copied.append(entry)
                total += located.size
        return copied

    def _keep_text_only(
        self, formats: list[int], copied: list[ClipboardEntry], overflow_position: int
    ) -> list[ClipboardEntry]:
        # Formats after the overflowing one are neither read nor rendered: the owner of a
        # delayed-rendering format would otherwise build each of them just to be dropped.
        copied_by_format = {entry.format_id: entry for entry in copied}
        kept: list[ClipboardEntry] = []
        dropped: list[str] = []
        for position, format_id in enumerate(formats):
            if format_id not in TEXT_FORMATS:
                if format_id in copied_by_format or position >= overflow_position:
                    dropped.append(self._label(format_id))
                continue
            if position < overflow_position:
                entry = copied_by_format.get(format_id)
            else:
                entry = self._copy_format(format_id)
            if entry is not None:
                kept.append(entry)
        logger.info(
            "the clipboard holds more than the snapshot limit of %d bytes; kept only the text "
            "formats and dropped %s",
            self._snapshot_limit,
            ", ".join(dropped),
        )
        return kept

    def _copy_format(self, format_id: int) -> ClipboardEntry | None:
        located = self._locate(format_id)
        return None if located is None else self._copy_located(located)

    def _locate(self, format_id: int) -> "_LocatedFormat | None":
        name = self._api.get_clipboard_format_name(format_id)
        if is_registered_format(format_id) and not name:
            logger.warning("not copying %s: it has no registered name", self._label(format_id))
            return None
        handle = self._api.get_clipboard_data(format_id)
        if not handle:
            logger.warning(
                "not copying %s: the clipboard has no data for it", self._label(format_id)
            )
            return None
        size = self._api.global_size(handle)
        if not size:
            logger.debug("not copying %s: it holds no data", self._label(format_id))
            return None
        return _LocatedFormat(
            format_id, name if is_registered_format(format_id) else None, handle, size
        )

    def _copy_located(self, located: "_LocatedFormat") -> ClipboardEntry | None:
        try:
            data = self._copy_global(located.handle, located.size)
        except ClipboardUnavailableError as error:
            label = format_label(located.format_id, located.name)
            logger.warning("not copying %s: %s", label, error)
            return None
        return ClipboardEntry(located.format_id, located.name, data)

    def _restore_entry(self, entry: ClipboardEntry) -> bool:
        label = format_label(entry.format_id, entry.format_name)
        format_id = (
            entry.format_id
            if entry.format_name is None
            else self._api.register_clipboard_format(entry.format_name)
        )
        if not format_id:
            logger.warning("not restoring %s: the format cannot be registered", label)
            return False
        try:
            written = self._set_data(format_id, entry.data)
        except ClipboardUnavailableError as error:
            logger.warning("not restoring %s: %s", label, error)
            return False
        if not written:
            logger.warning("not restoring %s: the clipboard rejected it", label)
        return written

    def _label(self, format_id: int) -> str:
        name = self._api.get_clipboard_format_name(format_id)
        return format_label(format_id, name)

    def _register_history_formats(self) -> dict[str, int]:
        # Without these formats the text still reaches the target; it only enters history, so
        # a failed registration is logged rather than raised.
        formats: dict[str, int] = {}
        for name in HISTORY_EXCLUSION_FORMATS:
            format_id = self._api.register_clipboard_format(name)
            if format_id:
                formats[name] = format_id
            else:
                logger.warning("cannot register the %s clipboard format", name)
        return formats

    @contextmanager
    def _opened(self) -> Iterator[None]:
        self._open()
        try:
            yield
        finally:
            self._api.close_clipboard()

    def _open(self) -> None:
        for attempt in range(1, self._retry.attempts + 1):
            if self._api.open_clipboard(self._owner):
                return
            if attempt < self._retry.attempts:
                self._sleep(self._retry.delay)
        owner_window = self._api.get_open_clipboard_window() or None
        owner_pid = (
            (self._api.get_window_process_id(owner_window) or None)
            if owner_window is not None
            else None
        )
        raise ClipboardHeldError(owner_pid=owner_pid, owner_window=owner_window)

    def _read_global(self, handle: int) -> bytes:
        return self._copy_global(handle, self._api.global_size(handle))

    def _copy_global(self, handle: int, size: int) -> bytes:
        # GlobalSize can exceed the size the source asked for, so trailing bytes are copied as
        # well; consumers of the formats Sahh restores read their own length fields.
        pointer = self._api.global_lock(handle)
        if not pointer:
            message = "the clipboard data cannot be read"
            raise ClipboardUnavailableError(message)
        try:
            return self._api.read_memory(pointer, size)
        finally:
            self._api.global_unlock(handle)

    def _set_data(self, format_id: int, data: bytes) -> bool:
        handle = self._allocate(data)
        # The system owns the memory only once SetClipboardData succeeds; until then it is
        # this process's to free.
        if self._api.set_clipboard_data(format_id, handle):
            return True
        self._api.global_free(handle)
        return False

    def _allocate(self, data: bytes) -> int:
        handle = self._api.global_alloc(GMEM_MOVEABLE, len(data))
        if not handle:
            message = "out of memory for clipboard text"
            raise ClipboardUnavailableError(message)
        pointer = self._api.global_lock(handle)
        if not pointer:
            self._api.global_free(handle)
            message = "out of memory for clipboard text"
            raise ClipboardUnavailableError(message)
        self._api.write_memory(pointer, data)
        self._api.global_unlock(handle)
        return handle


@dataclass(frozen=True, slots=True)
class _LocatedFormat:
    format_id: int
    name: str | None
    handle: int
    size: int


def _decode(data: bytes) -> str:
    end = _terminator_offset(data)
    return data[:end].decode(TEXT_ENCODING, ENCODING_ERRORS)


def _terminator_offset(data: bytes) -> int:
    # The terminator must start on a code-unit boundary: b"\x00\x00" can also span the high
    # byte of one code unit and the low byte of the next.
    for offset in range(0, len(data) - 1, CODE_UNIT_SIZE):
        if data[offset : offset + CODE_UNIT_SIZE] == TERMINATOR:
            return offset
    return len(data) - len(data) % CODE_UNIT_SIZE
