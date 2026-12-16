"""Errors raised by the release tooling."""


class ReleaseError(Exception):
    """A release input is missing or inconsistent, so nothing should be built from it."""
