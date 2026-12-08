"""Exception hierarchy for the package."""


class LafzError(Exception):
    """Base class for every error raised by the package."""


class InvalidConfidenceError(LafzError, ValueError):
    """Raised when a confidence or threshold lies outside the unit interval."""


class InvalidCodepointRangeError(LafzError, ValueError):
    """Raised when a code point range is empty or exceeds the Unicode code space."""


class InvalidMirroredPairError(LafzError, ValueError):
    """Raised when a mirrored pair does not consist of two single characters."""


class InvalidKeyStrokeError(LafzError, ValueError):
    """Raised when a key position, level or output of a keyboard layout is invalid."""


class InvalidWrapWidthError(LafzError, ValueError):
    """Raised when a wrap width is not a positive number of characters."""


class InvalidHotkeyError(LafzError, ValueError):
    """Raised when a hotkey description names an unknown key or modifier."""


class InvalidHistoryCapacityError(LafzError, ValueError):
    """Raised when a fix history is asked to hold no entries."""


class InvalidRetryPolicyError(LafzError, ValueError):
    """Raised when a retry policy allows no attempt or a negative delay."""


class LanguagePackError(LafzError):
    """Base class for errors about language packs."""


class PackValidationError(LanguagePackError):
    """Raised when a pack data file is malformed or inconsistent."""

    def __init__(self, source: str, detail: str) -> None:
        super().__init__(f"{source}: {detail}")
        self.source = source
        self.detail = detail


class PackNotFoundError(LanguagePackError, LookupError):
    """Raised when no loaded pack has the requested identifier."""


class PackSelectionError(LanguagePackError):
    """No single language pack fits a request that names none."""


class TextTransferError(LafzError):
    """Text could not be read from or written to a file or stream."""


class PluginLoadError(LafzError):
    """Raised when an entry point cannot be loaded or exposes the wrong kind of object."""


class FixerError(LafzError):
    """Base class for errors about fixer plugins."""


class FixerNotFoundError(FixerError, LookupError):
    """Raised when no registered fixer has the requested identifier."""


class DuplicateFixerError(FixerError):
    """Raised when two fixer factories share an identifier."""


class CapabilityMismatchError(FixerError):
    """Raised when a language pack lacks capabilities that a fixer requires."""


class PlatformError(LafzError):
    """Base class for failures reported by the operating system."""


class ClipboardUnavailableError(PlatformError):
    """Raised when the clipboard cannot be opened, read or written."""


class HotkeyRegistrationError(PlatformError):
    """Raised when a global hotkey cannot be registered."""


class InputInjectionError(PlatformError):
    """Raised when synthesized keyboard input does not reach the focused window."""
