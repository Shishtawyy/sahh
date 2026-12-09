from dataclasses import dataclass, field

from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.ui.presenters.target_picker import TargetPickerPresenter, TargetPickerViewModel

LAYOUT_A = KeyboardLayout("ar-101", {"en": "Arabic (101)"}, {KeyStroke("D01", 1): "x"})
LAYOUT_B = KeyboardLayout("fr", {"en": "French"}, {KeyStroke("D01", 1): "y"})


@dataclass
class FakeTargetPickerView:
    rendered: list[TargetPickerViewModel] = field(default_factory=list)
    accepted: bool = False
    dismissed: bool = False

    def apply_view_model(self, model: TargetPickerViewModel) -> None:
        self.rendered.append(model)

    def accept(self) -> None:
        self.accepted = True

    def dismiss(self) -> None:
        self.dismissed = True


def test_starts_with_first_candidate_selected_and_wraps_arrow_navigation() -> None:
    view = FakeTargetPickerView()
    presenter = TargetPickerPresenter(view, (LAYOUT_A, LAYOUT_B))
    presenter.start()

    assert [option.label for option in view.rendered[-1].options] == ["Arabic (101)", "French"]
    assert view.rendered[-1].selected_index == 0

    presenter.move_selection(1)
    assert view.rendered[-1].selected_index == 1

    presenter.move_selection(1)
    assert view.rendered[-1].selected_index == 0

    presenter.move_selection(-1)
    assert view.rendered[-1].selected_index == 1

    presenter.confirm_current()
    assert view.accepted
    assert presenter.chosen == LAYOUT_B


def test_clicking_option_or_cancelling_finishes_selection() -> None:
    ignored_view = FakeTargetPickerView()
    ignored_presenter = TargetPickerPresenter(ignored_view, (LAYOUT_A, LAYOUT_B))
    ignored_presenter.start()
    ignored_presenter.select_index(99)
    assert not ignored_view.accepted
    assert ignored_presenter.chosen is None

    click_view = FakeTargetPickerView()
    click_presenter = TargetPickerPresenter(click_view, (LAYOUT_A, LAYOUT_B))
    click_presenter.start()
    click_presenter.select_index(0)
    assert click_view.accepted
    assert click_presenter.chosen == LAYOUT_A

    cancel_view = FakeTargetPickerView()
    cancel_presenter = TargetPickerPresenter(cancel_view, (LAYOUT_A, LAYOUT_B))
    cancel_presenter.start()
    cancel_presenter.cancel()
    assert cancel_view.dismissed
    assert cancel_presenter.chosen is None


def test_empty_candidates_dismiss_on_confirm() -> None:
    view = FakeTargetPickerView()
    presenter = TargetPickerPresenter(view, ())
    presenter.start()
    presenter.move_selection(1)
    presenter.confirm_current()
    assert view.dismissed
    assert presenter.chosen is None
