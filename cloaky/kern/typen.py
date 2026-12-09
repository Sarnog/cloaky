"""Gedeelde begrippen als dataclasses: één definitie voor de hele app."""

from dataclasses import dataclass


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

    def vergroot(self, fractie: float) -> "Box":
        """Vergroot de box rondom met een fractie van breedte en hoogte (0.15 = 15% marge)."""
        dx = self.breedte * fractie
        dy = self.hoogte * fractie
        return Box(self.x1 - dx, self.y1 - dy, self.x2 + dx, self.y2 + dy)

    def begrens(self, breedte: int, hoogte: int) -> "Box":
        """Knipt de box af op de framegrenzen, zodat blur nooit buiten het beeld valt."""
        return Box(
            max(0.0, self.x1),
            max(0.0, self.y1),
            min(float(breedte), self.x2),
            min(float(hoogte), self.y2),
        )
