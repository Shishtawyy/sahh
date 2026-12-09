from collections.abc import Callable
from dataclasses import dataclass, field

from sahh.ui.presenters.tray import SystemTheme, TrayViewModel


@dataclass
class FakeThemeSource:
    theme: SystemTheme = SystemTheme.LIGHT
    _subscribers: list[Callable[[SystemTheme], None]] = field(default_factory=list)

    def current_theme(self) -> SystemTheme:
        return self.theme

    def subscribe(self, callback: Callable[[SystemTheme], None]) -> None:
        self._subscribers.append(callback)

    def set_theme(self, theme: SystemTheme) -> None:
        self.theme = theme
        for callback in list(self._subscribers):
            callback(theme)


@dataclass
class FakeTrayView:
    rendered: list[TrayViewModel] = field(default_factory=list)

    def render(self, model: TrayViewModel) -> None:
        self.rendered.append(model)

    @property
    def latest(self) -> TrayViewModel:
        return self.rendered[-1]
