"""Exception hierarchy for the package."""


class LafzError(Exception):
    """Base class for every error raised by the package."""


class InvalidConfidenceError(LafzError, ValueError):
    """Raised when a confidence or threshold lies outside the unit interval."""
