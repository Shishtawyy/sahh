import pytest

from sahh.core.layout import KeyboardLayout, KeyStroke
from sahh.errors import InvalidKeyStrokeError


def _layout(outputs: dict[KeyStroke, str]) -> KeyboardLayout:
    return KeyboardLayout("test", {"en": "Test"}, outputs)


@pytest.mark.parametrize("position", ["E00", "E12", "D13", "C01", "B10", "A03"])
def test_accepts_iso_9995_positions(position: str) -> None:
    assert KeyStroke(position, 1).position == position


@pytest.mark.parametrize("position", ["", "F01", "E1", "e01", "E15", "AD01"])
def test_rejects_positions_outside_the_iso_9995_grid(position: str) -> None:
    with pytest.raises(InvalidKeyStrokeError, match="position"):
        KeyStroke(position, 1)


@pytest.mark.parametrize("level", [0, 3, -1])
def test_rejects_levels_other_than_base_and_shift(level: int) -> None:
    with pytest.raises(InvalidKeyStrokeError, match="level"):
        KeyStroke("D01", level)


def test_returns_the_output_of_a_stroke() -> None:
    layout = _layout({KeyStroke("D01", 1): "q", KeyStroke("D01", 2): "Q"})
    assert layout.output(KeyStroke("D01", 2)) == "Q"


def test_returns_none_for_an_unmapped_stroke() -> None:
    assert _layout({KeyStroke("D01", 1): "q"}).output(KeyStroke("D02", 1)) is None


def test_rejects_empty_outputs() -> None:
    with pytest.raises(InvalidKeyStrokeError, match="empty"):
        _layout({KeyStroke("D01", 1): ""})


def test_outputs_cannot_be_changed_through_the_original_mapping() -> None:
    outputs = {KeyStroke("D01", 1): "q"}
    layout = _layout(outputs)
    outputs[KeyStroke("D02", 1)] = "w"
    assert layout.output(KeyStroke("D02", 1)) is None


def test_names_fall_back_to_the_identifier() -> None:
    layout = _layout({KeyStroke("D01", 1): "q"})
    assert layout.name_in("en") == "Test"
    assert layout.name_in("fr") == "test"


def test_strokes_are_ordered_by_position_then_level() -> None:
    layout = _layout({KeyStroke("D02", 1): "w", KeyStroke("D01", 2): "Q", KeyStroke("D01", 1): "q"})
    assert [stroke for stroke, _ in layout.items()] == [
        KeyStroke("D01", 1),
        KeyStroke("D01", 2),
        KeyStroke("D02", 1),
    ]


def test_normalizes_and_validates_windows_klid() -> None:
    layout = KeyboardLayout("us", {"en": "US"}, {KeyStroke("D01", 1): "q"}, windows_klid="00000409")
    assert layout.windows_klid == "00000409"
    upper = KeyboardLayout("ar", {"en": "AR"}, {KeyStroke("D01", 1): "x"}, windows_klid="0001040A")
    assert upper.windows_klid == "0001040a"

    with pytest.raises(InvalidKeyStrokeError, match="windows_klid"):
        KeyboardLayout("bad", {"en": "Bad"}, {KeyStroke("D01", 1): "q"}, windows_klid="409")
