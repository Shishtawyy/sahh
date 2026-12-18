from dataclasses import dataclass, field

from sahh.core.ports import InputBox
from sahh.ui.presenters.input_box import (
    INPUT_BOX_TITLE,
    INPUT_EDITOR_ACCESSIBLE_NAME,
    INPUT_HINT_TEXT,
    INPUT_PLACEHOLDER_TEXT,
    InputBoxPresenter,
    InputBoxViewModel,
)


@dataclass
class FakeInputBoxView:
    events: list[str] = field(default_factory=list)
    shown: list[InputBoxViewModel] = field(default_factory=list)

    def show_box(self, model: InputBoxViewModel) -> None:
        self.events.append("show")
        self.shown.append(model)

    def focus_box(self) -> None:
        self.events.append("focus")

    def hide_box(self) -> None:
        self.events.append("hide")


def test_presenter_satisfies_input_box_port() -> None:
    view = FakeInputBoxView()
    presenter = InputBoxPresenter(view)

    assert isinstance(presenter, InputBox)


def test_open_renders_view_model_and_second_open_focuses_without_clearing() -> None:
    view = FakeInputBoxView()
    presenter = InputBoxPresenter(view)
    submitted: list[str] = []

    presenter.open(submitted.append, lambda: None)

    assert presenter.is_open
    assert view.events == ["show"]
    assert view.shown == [
        InputBoxViewModel(
            title=INPUT_BOX_TITLE,
            editor_accessible_name=INPUT_EDITOR_ACCESSIBLE_NAME,
            placeholder_text=INPUT_PLACEHOLDER_TEXT,
            hint_text=INPUT_HINT_TEXT,
        )
    ]

    presenter.open(submitted.append, lambda: None)

    assert presenter.is_open
    assert view.events == ["show", "focus"]
    assert len(view.shown) == 1


def test_submit_hides_box_before_invoking_callback_at_most_once() -> None:
    view = FakeInputBoxView()
    presenter = InputBoxPresenter(view)
    submitted: list[tuple[str, list[str]]] = []

    def on_submit(text: str) -> None:
        submitted.append((text, list(view.events)))

    presenter.open(on_submit, lambda: None)
    presenter.submit("مرحبا\nبالعالم")
    presenter.submit("ignored")

    assert not presenter.is_open
    assert submitted == [("مرحبا\nبالعالم", ["show", "hide"])]
    assert view.events == ["show", "hide"]


def test_cancel_hides_box_before_invoking_callback_at_most_once() -> None:
    view = FakeInputBoxView()
    presenter = InputBoxPresenter(view)
    cancelled: list[list[str]] = []

    def on_cancel() -> None:
        cancelled.append(list(view.events))

    presenter.open(lambda _text: None, on_cancel)
    presenter.cancel()
    presenter.cancel()

    assert not presenter.is_open
    assert cancelled == [["show", "hide"]]
    assert view.events == ["show", "hide"]


def test_close_hides_box_without_running_submit_or_cancel_callbacks() -> None:
    view = FakeInputBoxView()
    presenter = InputBoxPresenter(view)
    callbacks: list[str] = []

    presenter.open(
        lambda text: callbacks.append(f"submit:{text}"),
        lambda: callbacks.append("cancel"),
    )
    presenter.close()
    presenter.submit("late")
    presenter.cancel()

    assert not presenter.is_open
    assert callbacks == []
    assert view.events == ["show", "hide"]
