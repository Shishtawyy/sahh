from dataclasses import dataclass, field

import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.adapters.windows.waiting import SentMessagePumpingSleeper


@dataclass
class FakeClock:
    now: float = 0.0

    def __call__(self) -> float:
        return self.now


@dataclass
class FakeMessageWaitApi:
    """Advances the clock by each wait's full timeout unless a sent message arrives first."""

    clock: FakeClock
    pending_after: list[float] = field(default_factory=list)
    waits: list[int] = field(default_factory=list)
    dispatched_at: list[float] = field(default_factory=list)

    def wait_for_sent_message(self, timeout_milliseconds: int) -> None:
        self.waits.append(timeout_milliseconds)
        deadline = self.clock.now + timeout_milliseconds / 1000
        arrivals = [moment for moment in self.pending_after if self.clock.now <= moment < deadline]
        self.clock.now = min(arrivals) if arrivals else deadline
        if arrivals:
            self.pending_after.remove(min(arrivals))

    def dispatch_sent_messages(self) -> None:
        self.dispatched_at.append(self.clock.now)


def test_dispatches_sent_messages_that_arrive_while_sleeping() -> None:
    clock = FakeClock()
    api = FakeMessageWaitApi(clock=clock, pending_after=[0.02, 0.05])

    SentMessagePumpingSleeper(api, clock=clock).sleep(0.1)

    assert api.dispatched_at[1:3] == [pytest.approx(0.02), pytest.approx(0.05)]
    assert clock.now == pytest.approx(0.1)


def test_a_sleep_without_messages_waits_once_for_the_whole_duration() -> None:
    clock = FakeClock()
    api = FakeMessageWaitApi(clock=clock)

    SentMessagePumpingSleeper(api, clock=clock).sleep(0.25)

    assert api.waits == [250]
    assert clock.now == pytest.approx(0.25)


def test_a_non_positive_duration_still_dispatches_pending_messages_without_waiting() -> None:
    clock = FakeClock()
    api = FakeMessageWaitApi(clock=clock)

    SentMessagePumpingSleeper(api, clock=clock).sleep(0.0)

    assert api.waits == []
    assert api.dispatched_at == [0.0]


@given(
    duration=st.floats(min_value=0.0, max_value=2.0),
    arrivals=st.lists(st.floats(min_value=0.0, max_value=2.0), max_size=5),
)
def test_never_returns_before_the_requested_duration(
    duration: float, arrivals: list[float]
) -> None:
    clock = FakeClock()
    api = FakeMessageWaitApi(clock=clock, pending_after=list(arrivals))

    SentMessagePumpingSleeper(api, clock=clock).sleep(duration)

    assert clock.now >= duration - 0.001
