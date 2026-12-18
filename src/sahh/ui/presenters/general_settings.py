"""Qt-free presenter and view model for the General settings section."""

from dataclasses import dataclass, replace
from typing import Protocol

from sahh.core.ports import SettingsStore
from sahh.core.startup import StartupService
from sahh.errors import StartupRegistrationError

GENERAL_SECTION_TITLE = "General"
START_WITH_WINDOWS_LABEL = "Start Sahh with Windows"
NOT_PACKAGED_NOTE = "Available in the installed application, not in a run from source."
NOT_SUPPORTED_NOTE = "Not available on this platform."


@dataclass(frozen=True, slots=True)
class GeneralSectionViewModel:
    """Presentation state of the General settings section."""

    title: str
    start_label: str
    start_checked: bool
    start_enabled: bool
    note: str
    error: str


class GeneralSectionView(Protocol):
    """Thin view for the General settings section."""

    def render_section(self, model: GeneralSectionViewModel) -> None:
        """Render ``model`` into the section's widgets."""
        ...


class GeneralSectionPresenter:
    """Applies the Start with Windows choice immediately."""

    def __init__(
        self,
        view: GeneralSectionView,
        settings_store: SettingsStore,
        startup: StartupService | None,
    ) -> None:
        """Create a presenter for the General section.

        Args:
            view: The section's view.
            settings_store: Where the choice is saved.
            startup: Applies the choice to the sign-in entry; ``None`` where the platform has
                no such entry.
        """
        self._view = view
        self._settings_store = settings_store
        self._startup = startup
        self._error = ""

    def load(self) -> None:
        """Read the saved choice and render the section."""
        self._error = ""
        self._render()

    def set_start_with_windows(self, *, enabled: bool) -> None:
        """Save the choice and apply it, showing the reason if the entry cannot change."""
        updated = replace(self._settings_store.load(), start_with_windows=enabled)
        self._settings_store.save(updated)
        self._error = ""
        if self._startup is not None:
            try:
                self._startup.apply(enabled=enabled)
            except StartupRegistrationError as error:
                # The choice stays saved, so the next start tries the entry again.
                self._error = str(error)
        self._render()

    def _render(self) -> None:
        settings = self._settings_store.load()
        self._view.render_section(
            GeneralSectionViewModel(
                title=GENERAL_SECTION_TITLE,
                start_label=START_WITH_WINDOWS_LABEL,
                start_checked=settings.start_with_windows,
                start_enabled=self._startup is not None and self._startup.available,
                note=self._note(),
                error=self._error,
            )
        )

    def _note(self) -> str:
        if self._startup is None:
            return NOT_SUPPORTED_NOTE
        if not self._startup.available:
            return NOT_PACKAGED_NOTE
        return ""
