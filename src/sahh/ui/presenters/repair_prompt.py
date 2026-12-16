"""Qt-free presenter and view model for the clipboard repair prompt near the tray."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Protocol

from sahh.core.ports import RepairNotice
from sahh.ui.presenters.history import format_fixer_label

FIX_TEXT = "Fix"
IGNORE_TEXT = "Ignore"
UNDO_TEXT = "Undo"
DISMISS_TEXT = "Dismiss"
PROMPT_TITLE = "Clipboard repair"
ASK_MESSAGE = "The copied text looks broken. {fixer} can fix it ({percent}% sure)."
FIXED_MESSAGE = "The clipboard text was fixed by {fixer}."
# Long enough to read two short lines and reach a button, short enough that a prompt the user
# ignores is gone before the next copy.
PROMPT_TIMEOUT_MILLISECONDS = 8000
PERCENT = 100


@dataclass(frozen=True, slots=True)
class RepairPromptViewModel:
    """Presentation state of one prompt.

    Attributes:
        prompt_id: Distinguishes this prompt from the ones it replaced, for its expiry.
        title: Heading and accessible name.
        message: What happened or what is offered; never the clipboard content.
        detail: The detection's evidence, shown as a tooltip.
        action_text: Label of the button that runs the offered action.
        dismiss_text: Label of the button that closes the prompt without side effects.
        timeout_milliseconds: Time after which the prompt closes on its own.
    """

    prompt_id: int
    title: str
    message: str
    detail: str
    action_text: str
    dismiss_text: str
    timeout_milliseconds: int


class RepairPromptView(Protocol):
    """Thin window that shows a prompt without taking focus."""

    def show_prompt(self, model: RepairPromptViewModel) -> None:
        """Show ``model``, replacing any prompt on screen, and start its expiry timer."""
        ...

    def hide_prompt(self) -> None:
        """Hide the prompt and stop its timer."""
        ...


class RepairPromptPresenter:
    """``RepairPrompt`` that formats notices and runs the chosen action once."""

    def __init__(
        self, view: RepairPromptView, timeout_milliseconds: int = PROMPT_TIMEOUT_MILLISECONDS
    ) -> None:
        """Create a presenter driving ``view``, whose prompts expire after the timeout."""
        self._view = view
        self._timeout = timeout_milliseconds
        self._action: Callable[[], None] | None = None
        self._prompt_id = 0

    def offer_fix(self, notice: RepairNotice, on_fix: Callable[[], None]) -> None:
        """Offer a fix with Fix and Ignore."""
        percent = round(notice.confidence * PERCENT)
        message = ASK_MESSAGE.format(fixer=format_fixer_label(notice.fixer_id), percent=percent)
        self._show(notice, message, FIX_TEXT, IGNORE_TEXT, on_fix)

    def offer_undo(self, notice: RepairNotice, on_undo: Callable[[], None]) -> None:
        """Report a fix with Undo."""
        message = FIXED_MESSAGE.format(fixer=format_fixer_label(notice.fixer_id))
        self._show(notice, message, UNDO_TEXT, DISMISS_TEXT, on_undo)

    def dismiss(self) -> None:
        """Close the prompt without running its action."""
        self._action = None
        self._view.hide_prompt()

    def choose_action(self) -> None:
        """Run the prompt's action, at most once, after closing it."""
        action = self._action
        self.dismiss()
        if action is not None:
            action()

    def choose_dismiss(self) -> None:
        """Close the prompt at the user's request; nothing changes."""
        self.dismiss()

    def expire(self, prompt_id: int) -> None:
        """Close prompt ``prompt_id`` when its time is up, unless another replaced it."""
        if prompt_id == self._prompt_id:
            self.dismiss()

    def _show(
        self,
        notice: RepairNotice,
        message: str,
        action_text: str,
        dismiss_text: str,
        action: Callable[[], None],
    ) -> None:
        self._prompt_id += 1
        self._action = action
        self._view.show_prompt(
            RepairPromptViewModel(
                prompt_id=self._prompt_id,
                title=PROMPT_TITLE,
                message=message,
                detail=notice.reason,
                action_text=action_text,
                dismiss_text=dismiss_text,
                timeout_milliseconds=self._timeout,
            )
        )
