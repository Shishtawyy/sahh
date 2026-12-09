"""Qt-free presenter and view model for the multi-layout target selector popup."""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from sahh.core.layout import KeyboardLayout

DEFAULT_DISPLAY_LANGUAGE = "en"


@dataclass(frozen=True, slots=True)
class TargetOptionViewModel:
    """One keyboard-layout choice rendered in the target selector popup."""

    layout_id: str
    label: str


@dataclass(frozen=True, slots=True)
class TargetPickerViewModel:
    """State of the target-layout popup list."""

    options: tuple[TargetOptionViewModel, ...]
    selected_index: int


class TargetPickerView(Protocol):
    """Thin popup view driven by ``TargetPickerPresenter``."""

    def apply_view_model(self, model: TargetPickerViewModel) -> None:
        """Display ``model`` in the popup list."""
        ...

    def accept(self) -> None:
        """Close the popup after confirming a choice."""
        ...

    def dismiss(self) -> None:
        """Close the popup without choosing a layout."""
        ...


class TargetPickerPresenter:
    """Handles keyboard and mouse selection over candidate target layouts."""

    def __init__(
        self,
        view: TargetPickerView,
        candidates: Sequence[KeyboardLayout],
        display_language: str = DEFAULT_DISPLAY_LANGUAGE,
    ) -> None:
        """Create a presenter over ``candidates`` (already ordered with recent target first)."""
        self._view = view
        self._candidates = tuple(candidates)
        self._options = tuple(
            TargetOptionViewModel(layout.layout_id, layout.name_in(display_language))
            for layout in self._candidates
        )
        self._selected_index = 0
        self._chosen: KeyboardLayout | None = None

    @property
    def chosen(self) -> KeyboardLayout | None:
        """Layout confirmed by the user, or ``None`` if cancelled."""
        return self._chosen

    def start(self) -> None:
        """Render the initial candidate list with the first item selected."""
        self._render()

    def move_selection(self, step: int) -> None:
        """Move the highlighted row by ``step``, wrapping around the list."""
        if not self._candidates:
            return
        self._selected_index = (self._selected_index + step) % len(self._candidates)
        self._render()

    def select_index(self, index: int) -> None:
        """Confirm the candidate at ``index`` (for example, from a mouse click)."""
        if not 0 <= index < len(self._candidates):
            return
        self._selected_index = index
        self._chosen = self._candidates[index]
        self._view.accept()

    def confirm_current(self) -> None:
        """Confirm whichever row is currently highlighted."""
        if not self._candidates:
            self._chosen = None
            self._view.dismiss()
            return
        self._chosen = self._candidates[self._selected_index]
        self._view.accept()

    def cancel(self) -> None:
        """Cancel target selection."""
        self._chosen = None
        self._view.dismiss()

    def _render(self) -> None:
        self._view.apply_view_model(
            TargetPickerViewModel(options=self._options, selected_index=self._selected_index)
        )
