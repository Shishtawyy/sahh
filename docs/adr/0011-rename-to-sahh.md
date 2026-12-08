# 0011. Rename the project to Sahh

Status: Accepted

## Context

The project started as Lafz (لفظ, "wording"). The design described the name as
language-neutral, but it describes no part of what the product does, and the people who need
the product are Arabic-script users: the text it repairs, converts and shapes is theirs. A name they read
without explanation is worth more than neutrality towards readers who do not need the tool.

## Decision

The project is named Sahh, written صح in Arabic script: the colloquial word for "correct",
which teachers commonly write beside a right answer.

- **Audience.** Arabic-script users are the primary audience, and صح is everyday vocabulary
  across Arabic-speaking regions.
- **Job.** The name states the product's job in one word: broken text becomes correct text.
- **Mark.** The brand mark can be built from the letters themselves, so the logo and the name
  say the same thing and the mark needs no separate symbol.

The Latin spelling Sahh is used for the package, the import path, the command, the
entry-point groups (`sahh.fixers`, `sahh.language_packs`) and the repository
(`github.com/Shishtawyy/sahh`).

A similarly named company, Sahha, sells a health data API. It is unrelated to this project and
works in another field; the spelling differs and the products do not overlap.

## Consequences

- Every module, command and plugin group changed name in one step. No release used the old
  names, so no compatibility aliases are kept; plugins registered under the old groups do not
  load.
- The clipboard format that tags the application's own writes is now `SahhOrigin`.
- Earlier ADRs and documents use the new name throughout. This record is the only place that
  keeps the old one.
- Searches for the name can surface the unrelated company; the Arabic form صح and the product
  description in the README and package metadata distinguish the two.
