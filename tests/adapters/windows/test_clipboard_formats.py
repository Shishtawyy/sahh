import pytest

from sahh.adapters.windows.clipboard_formats import (
    CF_DIB,
    CF_DIBV5,
    CF_HDROP,
    CF_OEMTEXT,
    CF_TEXT,
    CF_UNICODETEXT,
    TEXT_FORMATS,
    format_label,
    is_registered_format,
    unrestorable_name_reason,
    unrestorable_reason,
)

CF_BITMAP = 2
CF_METAFILEPICT = 3
CF_PALETTE = 9
CF_ENHMETAFILE = 14
CF_OWNERDISPLAY = 0x80
CF_DSPTEXT = 0x81
CF_DSPBITMAP = 0x82
CF_DSPMETAFILEPICT = 0x83
CF_DSPENHMETAFILE = 0x8E
CF_PRIVATEFIRST = 0x200
CF_PRIVATELAST = 0x2FF
CF_GDIOBJFIRST = 0x300
CF_GDIOBJLAST = 0x3FF


@pytest.mark.parametrize(
    "format_id",
    [
        CF_BITMAP,
        CF_PALETTE,
        CF_ENHMETAFILE,
        CF_METAFILEPICT,
        CF_OWNERDISPLAY,
        CF_DSPTEXT,
        CF_DSPBITMAP,
        CF_DSPMETAFILEPICT,
        CF_DSPENHMETAFILE,
        CF_PRIVATEFIRST,
        CF_PRIVATELAST,
        CF_GDIOBJFIRST,
        CF_GDIOBJLAST,
        18,
        0x0400,
        0xBFFF,
    ],
)
def test_formats_that_are_not_global_memory_cannot_be_restored(format_id: int) -> None:
    assert unrestorable_reason(format_id, frozenset({format_id})) is not None


@pytest.mark.parametrize("format_id", [4, 5, 6, CF_DIB, 10, 11, 12, CF_UNICODETEXT, CF_HDROP, 16])
def test_predefined_global_memory_formats_can_be_restored(format_id: int) -> None:
    assert unrestorable_reason(format_id, frozenset({format_id})) is None


@pytest.mark.parametrize("format_id", [0xC000, 0xC123, 0xFFFF])
def test_registered_formats_can_be_restored(format_id: int) -> None:
    assert unrestorable_reason(format_id, frozenset({format_id})) is None


@pytest.mark.parametrize("format_id", [CF_TEXT, CF_OEMTEXT])
def test_ansi_and_oem_text_are_synthesized_from_unicode_text(format_id: int) -> None:
    present = frozenset({format_id, CF_UNICODETEXT})
    reason = unrestorable_reason(format_id, present)
    assert reason is not None
    assert "CF_UNICODETEXT" in reason


@pytest.mark.parametrize("format_id", [CF_TEXT, CF_OEMTEXT])
def test_ansi_and_oem_text_stay_when_no_unicode_text_is_present(format_id: int) -> None:
    assert unrestorable_reason(format_id, frozenset({format_id})) is None


def test_both_device_independent_bitmap_formats_stay_because_the_original_is_unknown() -> None:
    present = frozenset({CF_DIB, CF_DIBV5, CF_BITMAP})
    assert unrestorable_reason(CF_DIB, present) is None
    assert unrestorable_reason(CF_DIBV5, present) is None


def test_only_registered_ids_are_registered_formats() -> None:
    assert is_registered_format(0xC000)
    assert is_registered_format(0xFFFF)
    assert not is_registered_format(0xBFFF)
    assert not is_registered_format(CF_HDROP)


def test_text_formats_are_the_unicode_text_and_its_locale() -> None:
    assert frozenset({CF_UNICODETEXT, 16}) == TEXT_FORMATS


def test_a_label_names_a_registered_format_by_its_name() -> None:
    assert format_label(0xC123, "PNG") == "PNG"


@pytest.mark.parametrize(
    ("format_id", "label"),
    [(CF_DIB, "CF_DIB"), (CF_HDROP, "CF_HDROP"), (CF_BITMAP, "CF_BITMAP"), (0x0400, "0x0400")],
)
def test_a_label_names_a_predefined_format_by_its_constant_or_number(
    format_id: int, label: str
) -> None:
    assert format_label(format_id, None) == label


def test_a_label_falls_back_to_the_number_for_an_unnamed_registered_format() -> None:
    assert format_label(0xC123, None) == "0xC123"


@pytest.mark.parametrize(
    "name", ["DataObject", "Ole Private Data", "dataobject", "OLE PRIVATE DATA"]
)
def test_ole_bookkeeping_formats_cannot_be_restored_whatever_the_case(name: str) -> None:
    reason = unrestorable_name_reason(name)
    assert reason is not None
    assert "OLE data object" in reason


@pytest.mark.parametrize(
    "name", [None, "", "PNG", "HTML Format", "Preferred DropEffect", "FileGroupDescriptorW"]
)
def test_other_registered_formats_are_not_excluded_by_name(name: str | None) -> None:
    assert unrestorable_name_reason(name) is None
