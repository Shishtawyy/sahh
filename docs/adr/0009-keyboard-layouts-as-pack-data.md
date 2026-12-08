# 0009. Describe keyboard layouts as pack data

Status: Accepted

## Context

Wrong-layout conversion maps each character to the physical key and shift level that types it
on one layout, then to the character the same key types on the other layout. The mapping is
language data. The operating system can describe installed layouts, but only on the platform
that has them, and its answer cannot be tested on Linux or reviewed in a pull request.

## Decision

Each keyboard layout is a TOML file in a pack root's `layouts/` directory. Keys are named by
their ISO/IEC 9995-1 position and list one or two outputs, the unshifted and the Shift level.
An output may hold several code points, such as the lam-alef keys of Arabic layouts. A language
pack that declares the `layout_swap` capability names the two layouts to swap between in a
`[layout_swap]` table, and the loader rejects a pack that has one without the other.

Conversion matches the longest output first and passes unmapped characters through unchanged.
The direction of a swap follows the characters that only one layout of the pair types; a tie
leaves the text unchanged.

## Consequences

- Layouts are reviewed, versioned and tested like any other pack data, and third-party packs
  can add them without code.
- The layout files must be kept in step with the operating system's definitions by hand.
- Detecting the pair from the layouts installed in the operating system, as `design.md`
  requires, is a later adapter that chooses between pack layouts; the conversion itself does
  not depend on it.
- AltGr levels are not represented. Layouts that need them require a schema change.
