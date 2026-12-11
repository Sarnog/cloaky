"""Gedeelde begrippen als dataclasses: één definitie voor de hele app."""

from dataclasses import dataclass

import numpy as np
import numpy.typing as npt


@dataclass(frozen=True, slots=True)
class Box:
    """Rechthoek in pixels, linksboven (x1, y1) tot rechtsonder (x2, y2)."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def breedte(self) -> float:
        return self.x2 - self.x1

    @property
    def hoogte(self) -> float:
        return self.y2 - self.y1

    @property
    def maat(self) -> float:
        """De grootste afmeting: de hoogte van een persoon, de breedte van een kenteken."""
        return max(self.breedte, self.hoogte)

    @property
    def midden(self) -> tuple[float, float]:
        return (self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2

    def verschuif(self, dx: float, dy: float) -> "Box":
        return Box(self.x1 + dx, self.y1 + dy, self.x2 + dx, self.y2 + dy)

    def overlap(self, ander: "Box") -> float:
        """Oppervlak dat de twee boxen gemeen hebben (0 bij geen overlap)."""
        breedte = min(self.x2, ander.x2) - max(self.x1, ander.x1)
        hoogte = min(self.y2, ander.y2) - max(self.y1, ander.y1)
        return max(breedte, 0.0) * max(hoogte, 0.0)

    def iou(self, ander: "Box") -> float:
        """Overlap gedeeld door gezamenlijk oppervlak (0 = geen overlap, 1 = identiek)."""
        overlap = self.overlap(ander)
        return overlap / (self.breedte * self.hoogte + ander.breedte * ander.hoogte - overlap)

    def vergroot(self, fractie: float) -> "Box":
        """Vergroot de box rondom met een fractie van breedte en hoogte (0.15 = 15% marge)."""
        dx = self.breedte * fractie
        dy = self.hoogte * fractie
        return Box(self.x1 - dx, self.y1 - dy, self.x2 + dx, self.y2 + dy)

    def begrens(self, breedte: int, hoogte: int) -> "Box":
        """Knipt de box af op het frame; een box buiten beeld krijgt breedte of hoogte 0."""

        # Elke coördinaat apart binnen [0, grens], zodat x2 >= x1 en y2 >= y1 blijft gelden
        def klem(waarde: float, grens: int) -> float:
            return min(max(waarde, 0.0), float(grens))

        return Box(
            klem(self.x1, breedte),
            klem(self.y1, hoogte),
            klem(self.x2, breedte),
            klem(self.y2, hoogte),
        )


# Aantal lichaamspunten van het pose-model (COCO); punt 0-4 vormen het hoofd
AANTAL_PUNTEN = 17
HOOFDPUNTEN = slice(0, 5)


@dataclass(frozen=True, slots=True, eq=False)
class Persoon:
    """Eén gedetecteerde of voorspelde persoon in één frame."""

    box: Box
    # (17, 3) met per punt x, y en zekerheid
    punten: npt.NDArray[np.float32]
    # Zekerheid (0-1): boxscore van het model maal de gemiddelde zekerheid van de lichaamspunten
    zekerheid: float

    def verschuif(self, dx: float, dy: float) -> "Persoon":
        punten = self.punten.copy()
        punten[:, :2] += (dx, dy)
        return Persoon(self.box.verschuif(dx, dy), punten, self.zekerheid)


# Persoon-ids vanaf dit getal zijn kentekens: ze delen de lijst, tracker en blur met personen
PLAAT_BEGIN = 1_000_000


def is_kenteken(persoon_id: int) -> bool:
    return persoon_id >= PLAAT_BEGIN


# Per frame de personen in beeld, op track-id: de uitkomst van de analyse
PersonenPerFrame = dict[int, dict[int, Persoon]]


def bereiken(per_frame: PersonenPerFrame) -> dict[int, tuple[int, int]]:
    """Per persoon-id het eerste en laatste frame waarin die voorkomt."""
    bereik: dict[int, tuple[int, int]] = {}
    for frame, personen in sorted(per_frame.items()):
        for i in personen:
            bereik[i] = (bereik.get(i, (frame, frame))[0], frame)
    return bereik
