import pytest
from hypothesis import given
from hypothesis import strategies as st

from lafz.core.hotkey import Hotkey, Modifier
from lafz.errors import InvalidHotkeyError


@pytest.mark.parametrize(
    ("text", "modifiers", "key"),
    [
        ("Ctrl+Alt+L", Modifier.CTRL | Modifier.ALT, "L"),
        ("ctrl+shift+p", Modifier.CTRL | Modifier.SHIFT, "P"),
        ("Win+F12", Modifier.WIN, "F12"),
        (" Alt + 1 ", Modifier.ALT, "1"),
        ("Shift+Ctrl+A", Modifier.CTRL | Modifier.SHIFT, "A"),
    ],
)
def test_parses_modifiers_and_key(text: str, modifiers: Modifier, key: str) -> None:
    assert Hotkey.parse(text) == Hotkey(modifiers, key)


def test_formats_in_a_fixed_modifier_order() -> None:
    assert str(Hotkey.parse("shift+win+alt+ctrl+k")) == "Ctrl+Alt+Shift+Win+K"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("L", "at least one modifier"),
        ("Ctrl+", "unknown key ''"),
        ("Ctrl+Alt", "unknown key 'ALT'"),
        ("Ctrl+Space", "unknown key 'SPACE'"),
        ("Ctrl+F25", "unknown key 'F25'"),
        ("Ctrl+F0", "unknown key 'F0'"),
        ("Hyper+L", "unknown modifier 'HYPER'"),
        ("Ctrl+Ctrl+L", "repeats modifier 'CTRL'"),
        ("", "unknown key ''"),
    ],
)
def test_rejects_invalid_hotkeys(text: str, message: str) -> None:
    with pytest.raises(InvalidHotkeyError, match=message):
        Hotkey.parse(text)


def test_rejects_invalid_keys_on_construction() -> None:
    with pytest.raises(InvalidHotkeyError, match="unknown key 'l'"):
        Hotkey(Modifier.CTRL, "l")
    with pytest.raises(InvalidHotkeyError, match="at least one modifier"):
        Hotkey(Modifier(0), "L")


KEYS = [*"ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789", *(f"F{number}" for number in range(1, 25))]
MODIFIER_SETS = st.lists(st.sampled_from(list(Modifier)), min_size=1, unique=True).map(
    lambda members: Modifier(sum(member.value for member in members))
)


@given(modifiers=MODIFIER_SETS, key=st.sampled_from(KEYS))
def test_formatting_round_trips(modifiers: Modifier, key: str) -> None:
    hotkey = Hotkey(modifiers, key)
    assert Hotkey.parse(str(hotkey)) == hotkey
