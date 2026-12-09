"""Repair of bracket pairs that an extractor reversed without mirroring."""

from collections.abc import Sequence

from sahh.core.script import MirroredPair


def repair_mirrored_pairs(line: str, pairs: Sequence[MirroredPair]) -> str:
    """Swap the characters of every pair in ``line`` that closes before it opens.

    A pair is swapped only when its characters are balanced, so lone characters such as the
    ``>`` of a comparison or the ``)`` of a list marker are kept.
    """
    for pair in pairs:
        if _is_inverted(line, pair):
            swap: dict[str, str | int | None] = {
                pair.opening: pair.closing,
                pair.closing: pair.opening,
            }
            line = line.translate(str.maketrans(swap))
    return line


def pairs_are_balanced(line: str, pairs: Sequence[MirroredPair]) -> bool:
    """Return whether every pair in ``line`` opens before it closes and none is left open."""
    return all(_is_balanced(line, pair) for pair in pairs)


def _is_balanced(line: str, pair: MirroredPair) -> bool:
    depth = 0
    for char in line:
        if char == pair.opening:
            depth += 1
        elif char == pair.closing:
            depth -= 1
        if depth < 0:
            return False
    return depth == 0


def _is_inverted(line: str, pair: MirroredPair) -> bool:
    if line.count(pair.opening) != line.count(pair.closing):
        return False
    depth = 0
    for char in line:
        if char == pair.opening:
            depth += 1
        elif char == pair.closing:
            depth -= 1
        if depth < 0:
            return True
    return False
