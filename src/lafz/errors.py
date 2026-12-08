"""Exception hierarchy for the package."""


class LafzError(Exception):
    """Base class for every error raised by the package."""


class InvalidConfidenceError(LafzError, ValueError):
    """Raised when a confidence or threshold lies outside the unit interval."""


class InvalidCodepointRangeError(LafzError, ValueError):
    """Raised when a code point range is empty or exceeds the Unicode code space."""


class InvalidMirroredPairError(LafzError, ValueError):
    """Raised when a mirrored pair does not consist of two single characters."""


class LanguagePackError(LafzError):
    """Base class for errors about language packs."""


class PackValidationError(LanguagePackError):
    """Raised when a pack data file is malformed or inconsistent."""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(f"{source}: {detail}")
        self.source = source
        self.detail = detail
