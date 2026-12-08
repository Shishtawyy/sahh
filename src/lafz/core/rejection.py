"""Diagnostics for plugin data that failed to load."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Rejection:
    """Plugin or data file that was skipped during discovery.

    Attributes:
        source: Entry point, directory or file that was skipped.
        reason: Why it was skipped.
    """

    source: str
    reason: str
