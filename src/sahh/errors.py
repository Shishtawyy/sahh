"""Exception hierarchy for the package."""


class SahhError(Exception):
    """Base class for every error raised by the package."""


class InvalidConfidenceError(SahhError, ValueError):
    """Raised when a confidence or threshold lies outside the unit interval."""


class InvalidCodepointRangeError(SahhError, ValueError):
    """Raised when a code point range is empty or exceeds the Unicode code space."""


class InvalidMirroredPairError(SahhError, ValueError):
    """Raised when a mirrored pair does not consist of two single characters."""


class InvalidKeyStrokeError(SahhError, ValueError):
    """Raised when a key position, level or output of a keyboard layout is invalid."""


class InvalidShapingDataError(SahhError, ValueError):
    """Raised when shaping data lacks forms for a letter or has entries of the wrong length."""


class InvalidLetterOrderDataError(SahhError, ValueError):
    """Raised when a letter-order model is inconsistent or holds values that are not numbers."""


class InvalidWrapWidthError(SahhError, ValueError):
    """Raised when a wrap width is not a positive number of characters."""


class InvalidHotkeyError(SahhError, ValueError):
    """Raised when a hotkey description names an unknown key or modifier."""


class InvalidHistoryCapacityError(SahhError, ValueError):
    """Raised when a fix history is asked to hold no entries."""


class InvalidRetryPolicyError(SahhError, ValueError):
    """Raised when a retry policy allows no attempt or a negative delay."""


class LanguagePackError(SahhError):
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


class TextTransferError(SahhError):
    """Text could not be read from or written to a file or stream."""


class PluginLoadError(SahhError):
    """Raised when an entry point cannot be loaded or exposes the wrong kind of object."""


class MissingAssetError(SahhError, FileNotFoundError):
    """Raised when a packaged UI asset file or directory cannot be found."""


class FixerError(SahhError):
    """Base class for errors about fixer plugins."""


class FixerNotFoundError(FixerError, LookupError):
    """Raised when no registered fixer has the requested identifier."""


class DuplicateFixerError(FixerError):
    """Raised when two fixer factories share an identifier."""


class CapabilityMismatchError(FixerError):
    """Raised when a language pack lacks capabilities that a fixer requires."""


class MissingShapingDataError(FixerError):
    """Raised when a shaping fixer is created for a script without shaping data."""


class PlatformError(SahhError):
    """Base class for failures reported by the operating system."""


class ClipboardUnavailableError(PlatformError):
    """Raised when the clipboard cannot be opened, read or written."""


class ClipboardHeldError(ClipboardUnavailableError):
    """Raised when another process keeps the clipboard open across retry attempts.

    Attributes:
        owner_pid: Process identifier of the window holding the clipboard, if known.
        owner_window: Operating-system window handle holding the clipboard, if known.
    """

    def __init__(
        self,
        owner_pid: int | None = None,
        owner_window: int | None = None,
    ) -> None:
        if owner_pid is not None and owner_window is not None:
            detail = (
                f"the clipboard is held by another application "
                f"(PID {owner_pid}, window 0x{owner_window:x})"
            )
        elif owner_pid is not None:
            detail = f"the clipboard is held by another application (PID {owner_pid})"
        elif owner_window is not None:
            detail = f"the clipboard is held by another application (window 0x{owner_window:x})"
        else:
            detail = "the clipboard is held by another application"
        super().__init__(detail)
        self.owner_pid = owner_pid
        self.owner_window = owner_window


class HotkeyRegistrationError(PlatformError):
    """Raised when a global hotkey cannot be registered."""


class StartupRegistrationError(PlatformError):
    """Raised when the entry that starts the application at sign-in cannot be read or changed."""


class StartupBlockedError(StartupRegistrationError):
    """Raised when the user or a policy turned the sign-in entry off or on outside Sahh."""


class InputInjectionError(PlatformError):
    """Raised when synthesized keyboard input does not reach the focused window.

    Attributes:
        requested: Number of key events asked to be inserted.
        inserted: Number of key events the operating system inserted.
        error_code: Operating-system error code when one was reported, otherwise ``None``.
    """

    def __init__(
        self,
        requested: int,
        inserted: int,
        error_code: int | None = None,
    ) -> None:
        detail = (
            f"keyboard input was blocked, possibly by an elevated window "
            f"(inserted {inserted} of {requested} events)"
            if error_code is None
            else (
                f"keyboard input was blocked: inserted {inserted} of {requested} events "
                f"(OS error {error_code})"
            )
        )
        super().__init__(detail)
        self.requested = requested
        self.inserted = inserted
        self.error_code = error_code
