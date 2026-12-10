"""Gebeurtenissen in een video (iemand komt in beeld, gaat weg, een masker begint of eindigt)."""

from bisect import bisect_left, bisect_right
from collections.abc import Sequence

from cloaky.kern.analyse import Analyse
from cloaky.kern.masker import Masker


def gebeurtenissen(analyse: Analyse | None, maskers: Sequence[Masker]) -> list[int]:
    """Frames waar een persoon, kenteken of masker begint of eindigt."""
    frames = {f for bereik in (analyse.bereiken().values() if analyse else ()) for f in bereik}
    frames |= {f for m in maskers for f in (m.van, m.tot)}
    return sorted(frames)


def volgende(frames: list[int], nu: int) -> int | None:
    """De eerstvolgende gebeurtenis na `nu`, of None."""
    i = bisect_right(frames, nu)
    return frames[i] if i < len(frames) else None


def vorige(frames: list[int], nu: int) -> int | None:
    """De laatste gebeurtenis vóór `nu`, of None."""
    i = bisect_left(frames, nu)
    return frames[i - 1] if i else None
