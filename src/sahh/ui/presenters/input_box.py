"""Qt-free presenter and view model for the pre-shaping input box."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

INPUT_BOX_TITLE = "Pre-shape Arabic text"
INPUT_EDITOR_ACCESSIBLE_NAME = "Text to pre-shape"
INPUT_PLACEHOLDER_TEXT = "Type Arabic text\u2026"
INPUT_HINT_TEXT = "Enter to paste \u00b7 Shift+Enter for new line \u00b7 Esc to cancel"


@dataclass(frozen=True, slots=True)
class InputBoxViewModel:
    """Presentation state of the pre-shaping input box."""

    title: str
    editor_accessible_name: str
    placeholder_text: str
    hint_text: str


class InputBoxView(Protocol):
    """Thin view for the pre-shaping input box."""

    def show_box(self, model: InputBoxViewModel) -> None:
        """Clear and show the input box near the cursor with ``model``."""
        ...

    def focus_box(self) -> None:
        """Bring an already open input box to the front without clearing its text."""
        ...

    def hide_box(self) -> None:
        """Hide the input box."""
        ...


class InputBoxPresenter:
    """``InputBox`` port implementation coordinating ``InputBoxView`` and core callbacks."""

    def __init__(self, view: InputBoxView) -> None:
        """Create a presenter driving ``view``."""
        self._view = view
        self._on_submit: Callable[[str], None] | None = None
        self._on_cancel: Callable[[], None] | None = None
        self._is_open = False

    @property
    def is_open(self) -> bool:
        """Whether the input box is currently awaiting user input."""
        return self._is_open

    def open(self, on_submit: Callable[[str], None], on_cancel: Callable[[], None]) -> None:
        """Show the input box, or focus it without clearing text when already open."""
        self._on_submit = on_submit
        self._on_cancel = on_cancel
        if self._is_open:
            self._view.focus_box()
            return
        self._is_open = True
        self._view.show_box(
            InputBoxViewModel(
                title=INPUT_BOX_TITLE,
                editor_accessible_name=INPUT_EDITOR_ACCESSIBLE_NAME,
                placeholder_text=INPUT_PLACEHOLDER_TEXT,
                hint_text=INPUT_HINT_TEXT,
            )
        )

    def submit(self, text: str) -> None:
        """Hide the input box and pass ``text`` to the active submit callback once."""
        if not self._is_open:
            return
        callback = self._on_submit
        self._clear()
        # Hiding before invoking the callback lets target focus settle before paste injection.
        self._view.hide_box()
        if callback is not None:
            callback(text)

    def cancel(self) -> None:
        """Hide the input box and invoke the active cancel callback once."""
        if not self._is_open:
            return
        callback = self._on_cancel
        self._clear()
        self._view.hide_box()
        if callback is not None:
            callback()

    def close(self) -> None:
        """Close the input box programmatically without running submit or cancel callbacks."""
        self._clear()
        self._view.hide_box()

    def _clear(self) -> None:
        self._is_open = False
        self._on_submit = None
        self._on_cancel = None
