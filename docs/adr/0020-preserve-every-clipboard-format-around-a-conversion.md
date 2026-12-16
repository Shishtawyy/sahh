# 0020. Preserve every clipboard format around a wrong-layout conversion

- **Status:** Accepted
- **Date:** 2026-12-16

## Context

A wrong-layout conversion copies the selection with Ctrl+C and pastes the result, so it
overwrites the clipboard twice. It saves the previous content first and puts it back after the
paste (ADR 0017 section 2, ADR 0018 section 2). The saved content was the Unicode text alone.
When the clipboard held an image, files copied in Explorer, rich text or a spreadsheet range,
the snapshot found no text and the restore emptied the clipboard. A screenshot from
Win+Shift+S was gone after one conversion with `Ctrl+ذ`.

Design section 2.2 makes every change reversible. Losing what the user copied earlier is a
change the user cannot reverse. This record amends the steps of ADR 0017 and ADR 0018 that save
and restore "the previous clipboard text".

## Decision

### 1. A platform-neutral snapshot behind two port methods

- `sahh.core.clipboard_snapshot.ClipboardSnapshot` is a frozen sequence of
  `ClipboardEntry(format_id, format_name, data)`. It holds integers, strings and bytes only,
  so `sahh.core` stays free of Windows types. The entries keep the order in which the source
  offered its formats, which is the source's priority order.
- `ClipboardBackend` gains `snapshot()` and `restore(snapshot)`. `read_text` and `write_text`
  stay for the paths that need only text. `LayoutFixService` takes the snapshot where it took
  the text, restores it on every path that ends without a paste of the old content, and
  restores it after a paste, a revert included.

### 2. What the Windows adapter copies

`WindowsClipboard.snapshot` enumerates the formats with `EnumClipboardFormats` and copies the
bytes of each HGLOBAL-backed format with `GlobalSize` and `GlobalLock`, in one open session.
It does not copy:

- **Handles that are not global memory.** `CF_BITMAP`, `CF_PALETTE`, `CF_ENHMETAFILE` and the
  GDI-object range 0x300 to 0x3FF hold GDI handles. `CF_METAFILEPICT` is global memory but holds
  an `HMETAFILE`. `CF_OWNERDISPLAY` and the `CF_DSP*` formats only describe a private format.
  The private range 0x200 to 0x2FF holds application-defined handles, and an identifier that
  is neither predefined nor registered is not known to be global memory. Touching such a
  handle with `GlobalLock` is undefined, so none of them is read.
- **Formats the system derives.** `CF_TEXT` and `CF_OEMTEXT` are skipped while `CF_UNICODETEXT`
  is present; the system converts on demand, and writing the conversion back would freeze it.
  `CF_BITMAP` is likewise derived from `CF_DIB` and `CF_DIBV5`, and is already excluded above.
- **Sahh's own tags.** The origin tag and the three history exclusion formats are written again
  by every restore, so a snapshot of Sahh's own earlier write is its text alone.
- **OLE bookkeeping formats.** The registered formats "DataObject" and "Ole Private Data"
  describe the source's live OLE data object instead of carrying data: the first holds the
  handle of the OLE clipboard window that owns it (NULL once the clipboard is flushed), the
  second the `FORMATETC` list behind it. `OleGetClipboard` reads them to decide whether the
  clipboard is OLE-owned and which media it offers. Restored under another owner they point at
  an object that no longer exists or promise media that are not on the clipboard, so Office and
  Explorer could fail to paste. Without them OLE builds its default data object from the plain
  formats, as it does for a source that never used OLE. They are skipped by name, ignoring
  case, and logged like the other skipped formats. The structure of both formats is taken from
  the `OleGetClipboard` documentation and from the Wine ole32 implementation
  (`dlls/ole32/clipboard.c`, `set_dataobject_format` and `ole_priv_data`).
- **Formats with no data, no name or no readable memory.** A registered format whose name
  cannot be read could not be restored across sessions. A format that fails to lock is logged
  at `WARNING` and skipped; one unreadable format does not stop a conversion.

`CF_DIB` and `CF_DIBV5` are both copied when both are offered. The system derives each from the
other, and the enumeration does not say which one the source set. Keeping the pair never loses
the original; it costs the size of the image twice, which the limit in section 4 bounds.

The classification lives in `sahh.adapters.windows.clipboard_formats` with the Win32
documentation references (*Standard Clipboard Formats* and *Clipboard Formats*).

### 3. Restore by name, in one session

Registered formats (identifiers 0xC000 to 0xFFFF) are saved with their name and restored by
`RegisterClipboardFormatW`, because their identifiers can differ between sessions. Predefined
formats are restored by identifier. `restore` empties the clipboard once, writes every entry in
order, and then writes the origin tag and the history exclusion formats of ADR 0018 section 2, so
the restored content stays out of Win+V history and the cloud clipboard and is not detected
again. A format that cannot be registered or is rejected is logged and skipped; if no format
is written, `restore` raises `ClipboardUnavailableError`. Restoring an empty snapshot empties
the clipboard without tags, as `clear` does.

### 4. A size bound

`DEFAULT_SNAPSHOT_LIMIT_BYTES` is 64 MiB in total. Formats are read in enumeration order, and
the size is read from the handle before any byte is copied. When a non-text format would pass
the limit, the snapshot keeps `CF_UNICODETEXT` and `CF_LOCALE`, stops reading, and logs at
`INFO` which formats were dropped and the limit. Formats after the one that overflowed are
never requested, so an owner that renders on demand, such as a spreadsheet, does not build
them. A text format is kept whatever its size.

### 5. Held and empty clipboards

`snapshot` and `restore` open the clipboard with the same retry policy as the text methods and
raise `ClipboardHeldError` when another process keeps it open. `LayoutFixService` retries both
inside its existing clipboard access timeout, and reports a clipboard that stays held as it
does for the other calls. An empty clipboard snapshots as an empty `ClipboardSnapshot` and
restores as an empty clipboard.

## Alternatives considered

- **`OleGetClipboard` and `OleSetClipboard`.** The data object returned by OLE keeps every
  format, including streams and storages that are not global memory. It needs COM on the Qt
  thread, and the restored clipboard then references a live object backed by the source
  application's memory instead of Sahh's own bytes. Rejected for lifetime and threading cost.
- **Keeping only one of `CF_DIB` and `CF_DIBV5`.** Halves the cost of an image, but drops the
  original whenever the system's pick is wrong, and the enumeration cannot say which is which.
- **Refusing to convert when the clipboard is large.** Would turn a size heuristic into a
  missing feature; keeping the text lets the conversion run.
- **Not touching the clipboard.** The selection can only be read through a copy in the general
  case, because UI Automation and edit-control messages reach only some applications (ADR 0018
  section 1).

## Consequences

- An image, a file list, rich text or a table copied earlier survives a conversion in any
  application that offers it as global memory.
- Formats that are not global memory are lost, and so is the lazy rendering of a source that
  produced its data on demand: the restored data is the bytes Sahh read. Clipboard content
  built by OLE with non-memory media, such as a file stream copied from a mail client, does
  not come back.
- Content that came from an OLE source is restored without its OLE data object. Consumers see
  the plain formats through a default data object, as they do for content from a source that
  never used OLE; media that existed only behind the original object are not restored.
- A clipboard above 64 MiB comes back as its text only. The log says what was dropped.
- Reading every format of a clipboard whose owner renders on demand makes that owner render
  them, up to the limit, on every press.
- The ctypes calls stay in `sahh.adapters.windows`; the service and the snapshot type are
  Qt-free and Windows-free, and the import contracts are unchanged.
