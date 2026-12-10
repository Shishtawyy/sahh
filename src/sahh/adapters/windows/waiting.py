"""Sleeping on the Qt thread without blocking Win32 messages sent to Sahh's windows."""

import math
import time
from collections.abc import Callable
from typing import Protocol

MILLISECONDS_PER_SECOND = 1000


class MessageWaitApi(Protocol):
    """Win32 calls for waiting on and delivering messages sent from other threads."""

    def wait_for_sent_message(self, timeout_milliseconds: int) -> None:
        """MsgWaitForMultipleObjectsEx on ``QS_SENDMESSAGE``; return on a message or timeout."""
        ...

    def dispatch_sent_messages(self) -> None:
        """PeekMessageW with ``PM_QS_SENDMESSAGE``: deliver sent messages, leave posted ones."""
        ...


class SentMessagePumpingSleeper:
    """Sleep while still answering messages that other threads send to this thread's windows.

    ``EmptyClipboard`` in another process sends ``WM_DESTROYCLIPBOARD`` to the current clipboard
    owner and waits for the reply. After a conversion the owner is Sahh's clipboard window on the
    Qt thread, so a plain ``time.sleep`` while polling for the target's copy blocks that copy until
    the poll gives up. Only sent messages are delivered: posted messages, including ``WM_HOTKEY``,
    stay queued for the Qt event loop, so no handler runs re-entrantly during a conversion.
    """

    def __init__(self, api: MessageWaitApi, clock: Callable[[], float] = time.monotonic) -> None:
        """Create a sleeper.

        Args:
            api: Win32 message-wait calls.
            clock: Monotonic clock in seconds.
        """
        self._api = api
        self._clock = clock

    def sleep(self, seconds: float) -> None:
        """Wait at least ``seconds``, delivering sent messages as they arrive."""
        deadline = self._clock() + max(0.0, seconds)
        self._api.dispatch_sent_messages()
        while (remaining := deadline - self._clock()) > 0:
            self._api.wait_for_sent_message(math.ceil(remaining * MILLISECONDS_PER_SECOND))
            self._api.dispatch_sent_messages()
