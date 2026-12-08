"""Splitting of text into paragraphs as the Unicode Bidirectional Algorithm sees them."""

import re
from collections.abc import Iterator

# Characters of bidi class B (UAX #9, rule P1): each ends a paragraph for the reordering, so
# each must end a line here. str.splitlines also splits on form feeds and U+2028, which stay
# inside a paragraph.
PARAGRAPH_SEPARATORS = "\n\r\x1c\x1d\x1e\x85\u2029"
_SEPARATOR_CLASS = re.escape(PARAGRAPH_SEPARATORS)
_LINE_PATTERN = re.compile(f"[^{_SEPARATOR_CLASS}]*(?:\r\n|[{_SEPARATOR_CLASS}])?")


def split_lines(text: str) -> Iterator[str]:
    """Yield the lines of ``text``, each with the separator that ends it."""
    return (line for line in _LINE_PATTERN.findall(text) if line)


def split_line_ending(line: str) -> tuple[str, str]:
    """Return ``line`` without its trailing paragraph separators, and those separators."""
    body = line.rstrip(PARAGRAPH_SEPARATORS)
    return body, line[len(body) :]
