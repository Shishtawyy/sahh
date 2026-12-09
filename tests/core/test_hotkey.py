import pytest
from hypothesis import given
from hypothesis import strategies as st

from sahh.core.hotkey import (
    BACKQUOTE_KEY,
    DEFAULT_LAYOUT_SWAP_HOTKEY,
    VALID_KEYS,
    Hotkey,
    Modifier,
)
from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.errors import InvalidHotkeyError


@pytest.mark.parametrize(
    ("text", "modifiers", "key"),
    [
        ("Ctrl+Alt+L", Modifier.CTRL | Modifier.ALT, "L"),
        ("ctrl+shift+p", Modifier.CTRL | Modifier.SHIFT, "P"),
        ("Win+F12", Modifier.WIN, "F12"),
        (" Alt + 1 ", Modifier.ALT, "1"),
        ("Shift+Ctrl+A", Modifier.CTRL | Modifier.SHIFT, "A"),
        ("Ctrl+Backquote", Modifier.CTRL, "Backquote"),
        ("ctrl+backquote", Modifier.CTRL, "Backquote"),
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
    with pytest.raises(InvalidHotkeyError, match="unknown key 'backquote'"):
        Hotkey(Modifier.CTRL, "backquote")
    with pytest.raises(InvalidHotkeyError, match="at least one modifier"):
        Hotkey(Modifier(0), "L")


def test_default_layout_swap_hotkey_is_ctrl_backquote() -> None:
    default_hotkey = DEFAULT_LAYOUT_SWAP_HOTKEY
    assert default_hotkey == Hotkey(Modifier.CTRL, BACKQUOTE_KEY)
    assert str(default_hotkey) == "Ctrl+Backquote"


def test_formats_backquote_using_layout_character_when_mapped() -> None:
    arabic_like = KeyboardLayout("test-rtl", {"en": "Test"}, {KeyStroke("E00", 1): "\u0630"})
    unmapped = KeyboardLayout("test-empty", {"en": "Empty"}, {KeyStroke("D01", 1): "q"})
    assert DEFAULT_LAYOUT_SWAP_HOTKEY.format_for_layout(arabic_like) == "Ctrl+\u0630"
    assert DEFAULT_LAYOUT_SWAP_HOTKEY.format_for_layout(unmapped) == "Ctrl+Backquote"
    assert DEFAULT_LAYOUT_SWAP_HOTKEY.format_for_layout(None) == "Ctrl+Backquote"
    assert Hotkey(Modifier.CTRL, "L").format_for_layout(arabic_like) == "Ctrl+L"


KEYS = sorted(VALID_KEYS)
MODIFIER_SETS = st.lists(st.sampled_from(list(Modifier)), min_size=1, unique=True).map(
    lambda members: Modifier(sum(member.value for member in members))
)


@given(modifiers=MODIFIER_SETS, key=st.sampled_from(KEYS))
def test_formatting_round_trips(modifiers: Modifier, key: str) -> None:
    hotkey = Hotkey(modifiers, key)
    assert Hotkey.parse(str(hotkey)) == hotkey
    assert Hotkey.parse(str(hotkey).lower()) == hotkey
    assert Hotkey.parse(str(hotkey).upper()) == hotkey
