"""In-memory stand-ins for the Win32 APIs the Windows adapters drive."""

from collections.abc import Sequence
from dataclasses import dataclass, field

from sahh.adapters.windows.clipboard import GMEM_MOVEABLE
from sahh.adapters.windows.input import KeyEvent
from sahh.errors import InputInjectionError

FIRST_REGISTERED_FORMAT = 0xC000
POINTER_SCALE = 0x1000


@dataclass
class FakeClipboardApi:
    """A clipboard with a global-memory heap and switches that make each call fail."""

    busy_attempts: int = 0
    busy_window: int = 0
    busy_pid: int = 0
    sequence_number: int = 1
    fail_empty: bool = False
    fail_alloc: bool = False
    fail_lock: bool = False
    fail_set_formats: set[int] = field(default_factory=set)
    fail_register: bool = False
    fail_register_names: set[str] = field(default_factory=set)
    fail_window: bool = False
    unreadable_formats: set[int] = field(default_factory=set)
    requested_formats: list[int] = field(default_factory=list)
    contents: dict[int, int] = field(default_factory=dict)
    heap: dict[int, bytearray] = field(default_factory=dict)
    formats: dict[str, int] = field(default_factory=dict)
    is_open: bool = False
    open_calls: int = 0
    owner: int = 0
    destroyed_windows: list[int] = field(default_factory=list)
    _next_handle: int = 1

    def create_owner_window(self) -> int:
        self.owner = 0 if self.fail_window else 0x5150
        return self.owner

    def destroy_window(self, window: int) -> bool:
        self.destroyed_windows.append(window)
        return True

    def open_clipboard(self, owner: int) -> bool:
        assert owner == self.owner
        self.open_calls += 1
        if self.open_calls <= self.busy_attempts:
            return False
        self.is_open = True
        return True

    def close_clipboard(self) -> bool:
        self.is_open = False
        return True

    def empty_clipboard(self) -> bool:
        assert self.is_open
        if self.fail_empty:
            return False
        for handle in self.contents.values():
            self.heap.pop(handle, None)
        self.contents.clear()
        self.sequence_number += 1
        return True

    def is_clipboard_format_available(self, format_id: int) -> bool:
        return format_id in self.contents

    def get_clipboard_data(self, format_id: int) -> int:
        assert self.is_open
        self.requested_formats.append(format_id)
        if format_id in self.unreadable_formats:
            return 0
        return self.contents.get(format_id, 0)

    def enum_clipboard_formats(self, previous: int) -> int:
        assert self.is_open
        available = list(self.contents)
        if previous == 0:
            return available[0] if available else 0
        position = available.index(previous) + 1
        return available[position] if position < len(available) else 0

    def get_clipboard_format_name(self, format_id: int) -> str | None:
        return next((name for name, known in self.formats.items() if known == format_id), None)

    def set_clipboard_data(self, format_id: int, handle: int) -> int:
        assert self.is_open
        if format_id in self.fail_set_formats:
            return 0
        self.contents[format_id] = handle
        self.sequence_number += 1
        return handle

    def register_clipboard_format(self, name: str) -> int:
        if self.fail_register or name in self.fail_register_names:
            return 0
        return self.formats.setdefault(name, FIRST_REGISTERED_FORMAT + len(self.formats))

    def global_alloc(self, flags: int, size: int) -> int:
        assert flags == GMEM_MOVEABLE
        if self.fail_alloc:
            return 0
        handle = self._next_handle
        self._next_handle += 1
        self.heap[handle] = bytearray(size)
        return handle

    def global_lock(self, handle: int) -> int:
        return 0 if self.fail_lock else handle * POINTER_SCALE

    def global_unlock(self, handle: int) -> bool:
        return handle in self.heap

    def global_free(self, handle: int) -> int:
        del self.heap[handle]
        return 0

    def global_size(self, handle: int) -> int:
        return len(self.heap[handle])

    def read_memory(self, pointer: int, size: int) -> bytes:
        return bytes(self.heap[pointer // POINTER_SCALE][:size])

    def write_memory(self, pointer: int, data: bytes) -> None:
        self.heap[pointer // POINTER_SCALE][: len(data)] = data

    def get_clipboard_sequence_number(self) -> int:
        return self.sequence_number

    def get_open_clipboard_window(self) -> int:
        return self.busy_window

    def get_window_process_id(self, window: int) -> int:
        if window == 0 or window != self.busy_window:
            return 0
        return self.busy_pid

    def leaked_handles(self) -> set[int]:
        """Return allocations that neither the clipboard owns nor anyone freed."""
        return set(self.heap) - set(self.contents.values())

    def copy_from_another_application(self, data: bytes, format_id: int) -> None:
        self.copy_formats_from_another_application((format_id, data))

    def copy_formats_from_another_application(self, *formats: tuple[int, bytes]) -> None:
        """Replace the content with ``formats``, in the order given."""
        self.contents = {}
        for format_id, data in formats:
            handle = self.global_alloc(GMEM_MOVEABLE, len(data))
            self.heap[handle][:] = data
            self.contents[format_id] = handle
        self.sequence_number += 1

    def data_of(self, format_id: int) -> bytes:
        """Return the bytes the clipboard holds for ``format_id``."""
        return bytes(self.heap[self.contents[format_id]])


@dataclass
class FakeHotkeyApi:
    """Records hotkey registrations and refuses combinations that are taken."""

    taken: set[tuple[int, int]] = field(default_factory=set)
    registered: dict[int, tuple[int, int]] = field(default_factory=dict)

    def register_hot_key(self, hotkey_id: int, modifiers: int, virtual_key: int) -> bool:
        if (modifiers, virtual_key) in self.taken:
            return False
        self.registered[hotkey_id] = (modifiers, virtual_key)
        return True

    def unregister_hot_key(self, hotkey_id: int) -> bool:
        return self.registered.pop(hotkey_id, None) is not None


@dataclass
class FakeInputApi:
    """Records injected key events; ``held`` lists keys the user is holding down."""

    held: set[int] = field(default_factory=set)
    blocked: bool = False
    max_inserted: int | None = None
    error_code: int | None = None
    sent: list[KeyEvent] = field(default_factory=list)

    def send_key_events(self, events: Sequence[KeyEvent]) -> None:
        limit = 0 if self.blocked else self.max_inserted
        if limit is not None and limit < len(events):
            self.sent.extend(events[:limit])
            raise InputInjectionError(
                requested=len(events), inserted=limit, error_code=self.error_code
            )
        self.sent.extend(events)

    def is_key_down(self, virtual_key: int) -> bool:
        return virtual_key in self.held


@dataclass
class FakeClipboardListenerApi:
    """Clipboard listener registry with formats that a test marks as present."""

    fail_window: bool = False
    fail_listener: bool = False
    fail_register: set[str] = field(default_factory=set)
    available: set[int] = field(default_factory=set)
    windows: set[int] = field(default_factory=set)
    listeners: set[int] = field(default_factory=set)
    destroyed: list[int] = field(default_factory=list)
    registered: dict[str, int] = field(default_factory=dict)
    _next_window: int = 0x5000

    def create_listener_window(self) -> int:
        if self.fail_window:
            return 0
        self._next_window += 1
        self.windows.add(self._next_window)
        return self._next_window

    def destroy_window(self, window: int) -> bool:
        self.windows.discard(window)
        self.destroyed.append(window)
        return True

    def add_clipboard_format_listener(self, window: int) -> bool:
        if self.fail_listener or window not in self.windows:
            return False
        self.listeners.add(window)
        return True

    def remove_clipboard_format_listener(self, window: int) -> bool:
        if window not in self.listeners:
            return False
        self.listeners.remove(window)
        return True

    def register_clipboard_format(self, name: str) -> int:
        if name in self.fail_register:
            return 0
        return self.registered.setdefault(name, FIRST_REGISTERED_FORMAT + len(self.registered))

    def is_clipboard_format_available(self, format_id: int) -> bool:
        return format_id in self.available

    def mark(self, name: str) -> None:
        self.available.add(self.register_clipboard_format(name))
