from dataclasses import dataclass, field

from sahh.core.ports import RepairNotice, RepairPrompt
from sahh.ui.presenters.repair_prompt import (
    FIX_TEXT,
    IGNORE_TEXT,
    PROMPT_TIMEOUT_MILLISECONDS,
    UNDO_TEXT,
    RepairPromptPresenter,
    RepairPromptViewModel,
)

NOTICE = RepairNotice("baked_repair", 0.917, "3 of 3 lines carry presentation forms", 12)


@dataclass
class FakePromptView:
    shown: list[RepairPromptViewModel] = field(default_factory=list)
    visible: bool = False

    def show_prompt(self, model: RepairPromptViewModel) -> None:
        self.shown.append(model)
        self.visible = True

    def hide_prompt(self) -> None:
        self.visible = False


class Calls:
    def __init__(self) -> None:
        self.count = 0

    def __call__(self) -> None:
        self.count += 1


def test_the_presenter_implements_the_prompt_port() -> None:
    assert isinstance(RepairPromptPresenter(FakePromptView()), RepairPrompt)


def test_an_offer_shows_fix_and_ignore_with_the_fixer_and_confidence() -> None:
    view = FakePromptView()
    RepairPromptPresenter(view).offer_fix(NOTICE, Calls())

    model = view.shown[-1]
    assert view.visible
    assert model.action_text == FIX_TEXT
    assert model.dismiss_text == IGNORE_TEXT
    assert "Baked-text repair" in model.message
    assert "92%" in model.message
    assert model.detail == NOTICE.reason
    assert model.timeout_milliseconds == PROMPT_TIMEOUT_MILLISECONDS


def test_an_undo_notice_shows_undo() -> None:
    view = FakePromptView()
    RepairPromptPresenter(view).offer_undo(NOTICE, Calls())
    assert view.shown[-1].action_text == UNDO_TEXT
    assert "fixed" in view.shown[-1].message


def test_choosing_the_action_hides_the_prompt_and_runs_it_once() -> None:
    view = FakePromptView()
    presenter = RepairPromptPresenter(view)
    on_fix = Calls()
    presenter.offer_fix(NOTICE, on_fix)

    presenter.choose_action()
    presenter.choose_action()

    assert not view.visible
    assert on_fix.count == 1


def test_ignoring_dismissing_and_expiry_have_no_side_effects() -> None:
    view = FakePromptView()
    presenter = RepairPromptPresenter(view)
    on_fix = Calls()

    presenter.offer_fix(NOTICE, on_fix)
    presenter.choose_dismiss()
    presenter.choose_action()
    presenter.offer_fix(NOTICE, on_fix)
    presenter.expire(view.shown[-1].prompt_id)
    presenter.choose_action()
    presenter.offer_fix(NOTICE, on_fix)
    presenter.dismiss()
    presenter.choose_action()

    assert on_fix.count == 0
    assert not view.visible


def test_the_timeout_can_be_shortened() -> None:
    view = FakePromptView()
    RepairPromptPresenter(view, timeout_milliseconds=20).offer_fix(NOTICE, Calls())
    assert view.shown[-1].timeout_milliseconds == 20


def test_a_new_prompt_replaces_the_previous_one_and_its_late_expiry_is_ignored() -> None:
    view = FakePromptView()
    presenter = RepairPromptPresenter(view)
    first, second = Calls(), Calls()
    presenter.offer_fix(NOTICE, first)
    stale = view.shown[-1].prompt_id
    presenter.offer_undo(NOTICE, second)

    presenter.expire(stale)
    presenter.choose_action()

    assert view.shown[-1].prompt_id != stale
    assert (first.count, second.count) == (0, 1)
