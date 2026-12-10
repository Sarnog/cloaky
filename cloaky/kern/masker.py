"""Handmatige maskers: een vorm met sleutelframes, voor wat het model niet automatisch vindt."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum

Punt = tuple[float, float]


class Vorm(Enum):
    # Ellips en rechthoek hebben twee hoekpunten (tegenover elkaar), een veelhoek er meerdere
    ELLIPS = "ellips"
    RECHTHOEK = "rechthoek"
    VEELHOEK = "veelhoek"


@dataclass(frozen=True)
class Masker:
    """Een handmatig gebied dat van frame `van` tot en met `tot` geblurd (of vrijgesteld) wordt.

    De vorm staat per sleutelframe vast; ertussen schuift elk punt rechtlijnig mee, en voor het
    eerste en na het laatste sleutelframe blijft de vorm staan.
    """

    vorm: Vorm
    # Frame -> hoekpunten in pixels van het frame; minstens één sleutelframe
    sleutels: Mapping[int, tuple[Punt, ...]]
    van: int
    tot: int
    # False: het gebied blijft bij Omkeren juist scherp
    blurren: bool = True
    # Eigen naam voor in de lijst; leeg = "Masker n"
    naam: str = ""

    def actief(self, frame: int) -> bool:
        return self.van <= frame <= self.tot

    def punten_op(self, frame: int) -> tuple[Punt, ...]:
        """De hoekpunten in dit frame, rechtlijnig tussen de sleutelframes."""
        vast = sorted(self.sleutels)
        voor = [f for f in vast if f <= frame]
        na = [f for f in vast if f >= frame]
        if not voor:
            return self.sleutels[vast[0]]
        begin = voor[-1]
        if not na or begin == na[0]:
            return self.sleutels[begin]
        einde = na[0]
        a, b = self.sleutels[begin], self.sleutels[einde]
        if len(a) != len(b):
            # Een veelhoek met een ander aantal punten kan niet meebewegen: de vorige blijft staan
            return a
        t = (frame - begin) / (einde - begin)
        return tuple(
            (xa + t * (xb - xa), ya + t * (yb - ya))
            for (xa, ya), (xb, yb) in zip(a, b, strict=True)
        )

    def met_sleutel(self, frame: int, punten: tuple[Punt, ...]) -> "Masker":
        """Dezelfde maskers met een nieuwe of vervangen sleutel op dit frame."""
        return replace(self, sleutels={**self.sleutels, frame: punten})
