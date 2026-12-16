"""Which Windows clipboard formats a snapshot can carry, and what to call them in logs.

A snapshot holds bytes, so it can carry only formats whose data is a self-contained block of
global memory (HGLOBAL). The rules follow the Win32 documentation:
https://learn.microsoft.com/windows/win32/dataxchg/standard-clipboard-formats and
https://learn.microsoft.com/windows/win32/dataxchg/clipboard-formats.
"""

from collections.abc import Collection

CF_TEXT = 1
CF_BITMAP = 2
CF_METAFILEPICT = 3
CF_OEMTEXT = 7
CF_DIB = 8
CF_PALETTE = 9
CF_UNICODETEXT = 13
CF_ENHMETAFILE = 14
CF_HDROP = 15
CF_LOCALE = 16
CF_DIBV5 = 17
CF_OWNERDISPLAY = 0x80
CF_DSPTEXT = 0x81
CF_DSPBITMAP = 0x82
CF_DSPMETAFILEPICT = 0x83
CF_DSPENHMETAFILE = 0x8E
CF_PRIVATEFIRST = 0x200
CF_PRIVATELAST = 0x2FF
CF_GDIOBJFIRST = 0x300
CF_GDIOBJLAST = 0x3FF
# RegisterClipboardFormat returns identifiers from 0xC000 through 0xFFFF.
FIRST_REGISTERED_FORMAT = 0xC000

# The formats a snapshot keeps when it has to be cut down to the text of the clipboard.
TEXT_FORMATS = frozenset({CF_UNICODETEXT, CF_LOCALE})

_GLOBAL_MEMORY_FORMATS = frozenset(
    {4, 5, 6, 10, 11, 12, CF_DIB, CF_UNICODETEXT, CF_HDROP, CF_LOCALE, CF_DIBV5}
)
_SYNTHESIZED_TEXT_FORMATS = frozenset({CF_TEXT, CF_OEMTEXT})

# The data of these formats is a GDI handle or holds one, so it is not a block of memory that
# can be copied and written back in another session.
_GDI_HANDLE_REASON = "its data is a GDI object handle, not global memory"
_METAFILE_REASON = "its global memory holds a metafile handle, so it is not self-contained"
_OWNER_DISPLAY_REASON = "it is an owner-display format, which only describes a private format"
_PRIVATE_REASON = "its data is an application-defined handle, not necessarily global memory"
_GDI_RANGE_REASON = "its identifier is in the range of GDI object formats"
_UNKNOWN_REASON = "it is not known to be backed by global memory"
_SYNTHESIZED_REASON = "the system synthesizes it from CF_UNICODETEXT, which is present"

_UNRESTORABLE_REASONS = {
    CF_BITMAP: _GDI_HANDLE_REASON,
    CF_PALETTE: _GDI_HANDLE_REASON,
    CF_ENHMETAFILE: _GDI_HANDLE_REASON,
    CF_DSPBITMAP: _GDI_HANDLE_REASON,
    CF_DSPENHMETAFILE: _GDI_HANDLE_REASON,
    CF_METAFILEPICT: _METAFILE_REASON,
    CF_DSPMETAFILEPICT: _METAFILE_REASON,
    CF_OWNERDISPLAY: _OWNER_DISPLAY_REASON,
    CF_DSPTEXT: _OWNER_DISPLAY_REASON,
}

# OleSetClipboard adds two registered formats that describe the source's live OLE data object
# instead of carrying data: "DataObject" holds the handle of the OLE clipboard window that owns
# the object (NULL once the clipboard is flushed), and "Ole Private Data" holds the FORMATETC
# list behind it. OleGetClipboard reads them to decide whether the clipboard is OLE-owned and
# which media it offers. Written back under another owner they point at an object that no longer
# exists or promise media that are not on the clipboard, whereas without them OLE builds its
# default data object from the plain formats, as it does for a source that never used OLE.
# References: OleGetClipboard,
# https://learn.microsoft.com/windows/win32/api/ole2/nf-ole2-olegetclipboard, and the structure
# of both formats in the Wine ole32 implementation, dlls/ole32/clipboard.c (set_dataobject_format
# and ole_priv_data).
_OLE_BOOKKEEPING_NAMES = frozenset({"dataobject", "ole private data"})
_OLE_BOOKKEEPING_REASON = "it describes the source's live OLE data object, not data"

_STANDARD_NAMES = {
    CF_TEXT: "CF_TEXT",
    CF_BITMAP: "CF_BITMAP",
    CF_METAFILEPICT: "CF_METAFILEPICT",
    4: "CF_SYLK",
    5: "CF_DIF",
    6: "CF_TIFF",
    CF_OEMTEXT: "CF_OEMTEXT",
    CF_DIB: "CF_DIB",
    CF_PALETTE: "CF_PALETTE",
    10: "CF_PENDATA",
    11: "CF_RIFF",
    12: "CF_WAVE",
    CF_UNICODETEXT: "CF_UNICODETEXT",
    CF_ENHMETAFILE: "CF_ENHMETAFILE",
    CF_HDROP: "CF_HDROP",
    CF_LOCALE: "CF_LOCALE",
    CF_DIBV5: "CF_DIBV5",
}


def is_registered_format(format_id: int) -> bool:
    """Return whether ``format_id`` came from RegisterClipboardFormat, so it has a name."""
    return format_id >= FIRST_REGISTERED_FORMAT


def unrestorable_reason(format_id: int, present: Collection[int]) -> str | None:
    """Return why a snapshot cannot carry ``format_id``, or ``None`` if it can.

    Args:
        format_id: A format on the clipboard.
        present: Every format on the clipboard, which decides whether the system synthesized
            ``format_id`` from another one.
    """
    if is_registered_format(format_id):
        return None
    if format_id in _SYNTHESIZED_TEXT_FORMATS and CF_UNICODETEXT in present:
        # The system derives CF_TEXT and CF_OEMTEXT on demand from CF_UNICODETEXT, so writing
        # them back would only freeze a lossy conversion of the text.
        return _SYNTHESIZED_REASON
    if format_id in _GLOBAL_MEMORY_FORMATS or format_id in _SYNTHESIZED_TEXT_FORMATS:
        # CF_DIB and CF_DIBV5 are synthesized from each other, and the enumeration does not say
        # which one the source set, so both stay rather than risk dropping the original.
        return None
    return _fixed_reason(format_id)


def _fixed_reason(format_id: int) -> str:
    if format_id in _UNRESTORABLE_REASONS:
        return _UNRESTORABLE_REASONS[format_id]
    if CF_PRIVATEFIRST <= format_id <= CF_PRIVATELAST:
        return _PRIVATE_REASON
    if CF_GDIOBJFIRST <= format_id <= CF_GDIOBJLAST:
        return _GDI_RANGE_REASON
    return _UNKNOWN_REASON


def unrestorable_name_reason(name: str | None) -> str | None:
    """Return why a snapshot cannot carry the registered format ``name``, or ``None`` if it can.

    Registered names are case-insensitive, so the comparison ignores case.
    """
    if name and name.casefold() in _OLE_BOOKKEEPING_NAMES:
        return _OLE_BOOKKEEPING_REASON
    return None


def format_label(format_id: int, name: str | None) -> str:
    """Return a readable name of a format for log messages."""
    if name:
        return name
    return _STANDARD_NAMES.get(format_id, f"0x{format_id:04X}")
