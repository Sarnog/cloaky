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
