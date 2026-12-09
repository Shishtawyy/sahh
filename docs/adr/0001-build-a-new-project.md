# 0001. Build a new project rather than extend an existing tool

Status: Accepted; reused libraries revised by [0013](0013-remove-lexical-order-evidence.md)
and [0014](0014-in-house-shaper-from-ucd-data.md)

## Context

Several open-source tools convert text typed with the wrong keyboard layout between Arabic
and English, on Windows, macOS and Linux. Each covers that single feature, uses its own
per-platform code base, and has a small or absent contributor community. Repair of baked text
(presentation forms in visual order) and pre-shaping exist only as libraries or manual web and
desktop tools. No maintained tool combines the three features on Windows and Linux.

The intended product depends on a plugin architecture, data-driven language support, and
strict reversibility guarantees. Retrofitting these into an existing single-feature code base
would require rewriting most of it and agreeing on architecture with maintainers who have not
asked for that direction.

## Decision

Build Sahh as a new project. Reuse established libraries for the hard algorithms (python-bidi,
arafix, arabic-reshaper) instead of reimplementing them. Credit related tools in the README.

## Consequences

- Full control over architecture, quality bar and roadmap.
- The wrong-layout feature duplicates functionality available elsewhere; Sahh differentiates
  through clipboard repair, pre-shaping and multi-language packs.
- Maintenance and community building start from zero.
