import threading

import pytest

from sahh.adapters.windows.startup import (
    StartupTaskState,
    call_in_worker,
    startup_task_state,
)

TIMEOUT_SECONDS = 5.0
SHORT_TIMEOUT_SECONDS = 0.05
NO_TASK = "no startup task"


def test_the_worker_returns_the_result_of_the_call() -> None:
    assert call_in_worker(lambda: 2, timeout_seconds=TIMEOUT_SECONDS) == 2


def test_an_os_error_in_the_worker_reaches_the_caller_unchanged() -> None:
    def fail() -> int:
        raise FileNotFoundError(NO_TASK)

    with pytest.raises(FileNotFoundError, match=NO_TASK):
        call_in_worker(fail, timeout_seconds=TIMEOUT_SECONDS)


@pytest.mark.parametrize(
    "error",
    [ModuleNotFoundError("winrt"), RuntimeError("apartment"), AttributeError("get")],
    ids=lambda error: type(error).__name__,
)
def test_any_other_error_in_the_worker_reaches_the_caller_as_an_os_error(
    error: Exception,
) -> None:
    def fail() -> int:
        raise error

    with pytest.raises(OSError, match=str(error)) as caught:
        call_in_worker(fail, timeout_seconds=TIMEOUT_SECONDS)

    assert caught.value.__cause__ is error


def test_a_worker_that_does_not_answer_times_out() -> None:
    release = threading.Event()

    def hang() -> int:
        release.wait(TIMEOUT_SECONDS)
        return 0

    try:
        with pytest.raises(TimeoutError):
            call_in_worker(hang, timeout_seconds=SHORT_TIMEOUT_SECONDS)
    finally:
        release.set()


@pytest.mark.parametrize("state", list(StartupTaskState))
def test_every_known_state_value_converts(state: StartupTaskState) -> None:
    assert startup_task_state(int(state)) is state


def test_an_unknown_state_value_is_an_os_error() -> None:
    with pytest.raises(OSError, match="unknown startup task state 7"):
        startup_task_state(7)
