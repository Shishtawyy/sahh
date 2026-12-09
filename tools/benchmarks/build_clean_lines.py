"""Extract clean Arabic lines for the letter-order benchmark from pinned translations.

Usage:
    uv run python -m tools.benchmarks.build_clean_lines \
        --firefox path/to/firefox-l10n/ar --django path/to/django/django \
        --pud path/to/ar_pud-ud-test.conllu --chromium path/to/chromium-xtb-directory \
        --android path/to/android-strings-directory

None of these sources is used to train the letter-order model (ADR 0015). The development
lines tune it; the held-out lines decide acceptance at the shipped threshold; the confirmation
lines were added after the held-out lines had been scored more than once, and were scored once,
with the final model:

- development: Firefox translations of mozilla-l10n/firefox-l10n at commit
  ac949b42e9fd277d42467a7cc56ef366de853e32 (MPL 2.0), Django translations of django/django at
  commit 772fe0ac781c31cba6827337dcaeb7f08b7473b2 (BSD 3-Clause) and the sentences of
  UniversalDependencies/UD_Arabic-PUD at commit c606299bc9eb8baa6c61c8dd3efc9a0fbf73aa87
  (CC BY-SA 3.0);
- held out: Chromium translations of chromium/chromium at commit
  40db13ad01637211791b3036dbaaefb10e346f00 (BSD 3-Clause), messages without placeholders,
  less any line also in the development set;
- confirmation: Arabic string resources of Android, core/res and packages/SystemUI of
  aosp-mirror/platform_frameworks_base at commit 1cdfff555f4a21f71ccc978290e2e212e2f8b168 and
  res of aosp-mirror/platform_packages_apps_settings at commit
  7c598253ff60f06f8e6fe046f18fd88e9daa72d3 (Apache 2.0), strings without placeholders, less
  any line of the other sets.

Each source is checked against its SHA-256 digest; a directory's digest covers the relative
path and digest of every file it contributes. Lines are written verbatim, one per line, each
source to its own file so that it keeps its licence.
"""

import argparse
import hashlib
import logging
import re
from collections.abc import Collection, Iterable, Sequence
from pathlib import Path
from xml.etree import ElementTree

SOURCE_DIGESTS = {
    "firefox": "c3329a9fcb5fc955abbba7125e56084f1740ed4cad5df59f54f60bc80939639a",
    "django": "3d5cd5570e6c6a894536566847ef5610bc5eb808b33570cf6422e30e19e6757e",
    "pud": "befc6dd18b5b8803644ae8208e2e5f52c0957a36437627c05110914ec42281a3",
    "android": "81d5592d3db7cb1662805705bf31c9fedc06c1fc9916fae0ed3afccc7a3bdd38",
    "chromium": "99915ca8e179183609a4e4d27c826b0b0ee9d6ad80c7018cf3c9fc876a7e24bb",
}
CHROMIUM_FILES = (
    "ash_strings_ash_strings_ar.xtb",
    "chrome_app_resources_chromium_strings_ar.xtb",
    "chrome_app_resources_generated_resources_ar.xtb",
    "chrome_app_resources_google_chrome_strings_ar.xtb",
    "components_strings_components_chromium_strings_ar.xtb",
    "components_strings_components_strings_ar.xtb",
    "ui_strings_translations_ui_strings_ar.xtb",
)
# Each file is saved as its repository path relative to the repository root, with slashes
# replaced by underscores.
ANDROID_FILES = (
    "frameworks_base_core_res_res_values-ar_strings.xml",
    "frameworks_base_packages_SystemUI_res_values-ar_strings.xml",
    "packages_apps_Settings_res_values-ar_strings.xml",
)
ROOT = Path(__file__).resolve().parents[2]
DEFAULT_OUTPUT = ROOT / "tests" / "benchmarks" / "data"

# Hamza to yeh: a line holding none of these letters is not Arabic text.
ARABIC_LETTER = re.compile("[\u0621-\u064a]")
FLUENT_ENTRY = re.compile(r"^(?:[A-Za-z][\w-]*|\.[\w-]+)\s*=\s*(.*)$")
FLUENT_VARIANT = re.compile(r"^\*?\[[\w-]+\]\s*(.*)$")
FLUENT_STRUCTURE = re.compile(r"^(?:\{.*->|\})$")
PO_STRING = re.compile(r'^(msgid|msgstr(?:\[\d+\])?|msgctxt|msgid_plural)?\s*"(.*)"$')
PO_ESCAPE = re.compile(r"\\(.)")
PO_ESCAPES = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}
PUD_TEXT = "# text = "
TRANSLATION_TAG = "translation"
# ICU message syntax marks plural and select messages, whose branches are not lines of text.
ICU_SYNTAX = re.compile(r",\s*(?:plural|select|selectordinal)\s*,")

ANDROID_STRING_TAG = "string"
# printf-style format specifiers, such as %s, %1$d and %.2f, stand for values filled in later.
ANDROID_FORMAT = re.compile(r"%(?:\d+\$)?[-#+ 0,(]*\d*(?:\.\d+)?[a-zA-Z%]")
ANDROID_ESCAPE = re.compile(r"\\(.)")
ANDROID_ESCAPES = {"n": "\n", "t": "\t"}

_LOGGER = logging.getLogger(__name__)


class SourceMismatchError(Exception):
    """A source is missing or is not the pinned version."""


def verify(source: str, digest: str) -> None:
    """Check ``digest`` against the pin of ``source``.

    Raises:
        SourceMismatchError: The digest differs from the pin.
    """
    if SOURCE_DIGESTS[source] != digest:
        message = f"{source} is not the pinned version (SHA-256 {digest})"
        raise SourceMismatchError(message)


def file_digest(path: Path) -> str:
    """Return the SHA-256 digest of ``path``."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree_digest(root: Path, files: Iterable[Path]) -> str:
    """Return a digest of the path relative to ``root`` and the digest of each of ``files``."""
    summary = "".join(
        f"{path.relative_to(root).as_posix()}\t{file_digest(path)}\n" for path in sorted(files)
    )
    return hashlib.sha256(summary.encode("utf-8")).hexdigest()


def firefox_lines(root: Path) -> list[str]:
    """Return the message values, attributes, variants and continuation lines of Fluent files."""
    lines: list[str] = []
    for path in sorted(root.rglob("*.ftl")):
        for raw in path.read_text(encoding="utf-8").splitlines():
            text = _fluent_text(raw.strip())
            if text:
                lines.append(text)
    return lines


def _fluent_text(line: str) -> str:
    if not line or line.startswith("#") or FLUENT_STRUCTURE.match(line):
        return ""
    for pattern in (FLUENT_ENTRY, FLUENT_VARIANT):
        match = pattern.match(line)
        if match:
            return match.group(1).strip()
    return line


def django_lines(root: Path) -> list[str]:
    """Return the translated strings of gettext catalogues, unescaped and split into lines."""
    lines: list[str] = []
    for path in sorted(root.rglob("*.po")):
        lines.extend(_po_translations(path.read_text(encoding="utf-8")))
    return lines


def _po_translations(catalogue: str) -> list[str]:
    translations: list[str] = []
    current: list[str] | None = None
    for raw in [*catalogue.splitlines(), ""]:
        match = PO_STRING.match(raw.strip())
        keyword = match.group(1) if match else None
        if match and keyword is None:
            if current is not None:
                current.append(match.group(2))
            continue
        if current is not None:
            translations.extend(_unescaped("".join(current)).splitlines())
            current = None
        if match and keyword is not None and keyword.startswith("msgstr"):
            current = [match.group(2)]
    return translations


def _unescaped(text: str) -> str:
    return PO_ESCAPE.sub(lambda match: PO_ESCAPES.get(match.group(1), match.group(0)), text)


def pud_lines(path: Path) -> list[str]:
    """Return the sentence text of a CoNLL-U treebank."""
    return [
        line.removeprefix(PUD_TEXT)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith(PUD_TEXT)
    ]


def chromium_lines(paths: Iterable[Path]) -> list[str]:
    """Return the lines of translation messages that hold no placeholder or ICU syntax."""
    lines: list[str] = []
    for path in paths:
        # The digest check pins each file before it is parsed, so the XML holds no entity
        # declarations or other untrusted constructs.
        bundle = ElementTree.fromstring(path.read_bytes())  # noqa: S314
        for message in bundle.iter(TRANSLATION_TAG):
            if len(message) or not message.text or ICU_SYNTAX.search(message.text):
                continue
            lines.extend(message.text.splitlines())
    return lines


def android_lines(paths: Iterable[Path]) -> list[str]:
    """Return the lines of Android string resources that hold no placeholder, unescaped."""
    lines: list[str] = []
    for path in paths:
        # The digest check pins each file before it is parsed, so the XML holds no entity
        # declarations or other untrusted constructs.
        resources = ElementTree.fromstring(path.read_bytes())  # noqa: S314
        for string in resources.iter(ANDROID_STRING_TAG):
            text = string.text
            if len(string) or not text or ANDROID_FORMAT.search(text):
                continue
            if len(text) > 1 and text.startswith('"') and text.endswith('"'):
                text = text[1:-1]
            lines.extend(_android_unescaped(text).splitlines())
    return lines


def _android_unescaped(text: str) -> str:
    return ANDROID_ESCAPE.sub(
        lambda match: ANDROID_ESCAPES.get(match.group(1), match.group(1)), text
    )


def clean_lines(lines: Iterable[str], excluded: Collection[str] = ()) -> list[str]:
    """Return the distinct stripped lines holding an Arabic letter, in first-seen order.

    Args:
        lines: Raw lines of a source.
        excluded: Lines to leave out, such as those of another set.
    """
    stripped = (line.strip() for line in lines)
    return list(
        dict.fromkeys(
            line for line in stripped if ARABIC_LETTER.search(line) and line not in excluded
        )
    )


def _write(path: Path, lines: Sequence[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8", newline="\n")
    _LOGGER.info("%s: %d lines", path, len(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--firefox", type=Path, required=True, help="firefox-l10n ar directory")
    parser.add_argument("--django", type=Path, required=True, help="django package directory")
    parser.add_argument("--pud", type=Path, required=True, help="ar_pud-ud-test.conllu")
    parser.add_argument("--chromium", type=Path, required=True, help="directory of .xtb files")
    parser.add_argument("--android", type=Path, required=True, help="directory of strings.xml")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    chromium = [arguments.chromium / name for name in CHROMIUM_FILES]
    android = [arguments.android / name for name in ANDROID_FILES]
    try:
        verify("firefox", tree_digest(arguments.firefox, arguments.firefox.rglob("*.ftl")))
        verify("django", tree_digest(arguments.django, arguments.django.rglob("*.po")))
        verify("pud", file_digest(arguments.pud))
        verify("chromium", tree_digest(arguments.chromium, chromium))
        verify("android", tree_digest(arguments.android, android))
    except SourceMismatchError as error:
        raise SystemExit(str(error)) from error
    output: Path = arguments.output
    development = {
        "firefox": clean_lines(firefox_lines(arguments.firefox)),
        "django": clean_lines(django_lines(arguments.django)),
        "pud": clean_lines(pud_lines(arguments.pud)),
    }
    for name, lines in development.items():
        _write(output / "development" / f"{name}.txt", lines)
    # Lines also found in the development set were seen while the parameters were chosen.
    seen = {line for lines in development.values() for line in lines}
    held_out = clean_lines(chromium_lines(chromium), seen)
    _write(output / "held-out" / "chromium.txt", held_out)
    seen.update(held_out)
    _write(output / "confirmation" / "android.txt", clean_lines(android_lines(android), seen))


if __name__ == "__main__":
    main()
