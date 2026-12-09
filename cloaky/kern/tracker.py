"""Volgt personen over frames heen: eenvoudige IoU-tracker met snelheidsvoorspelling."""

from dataclasses import dataclass

from cloaky.kern.typen import Persoon

# Minimale overlap tussen voorspelde en gedetecteerde box om als dezelfde persoon te gelden
MIN_OVERLAP = 0.3
# Zoveel detectierondes mag een persoon gemist worden voor het spoor vervalt
MAX_GEMIST = 4
# Aandeel van de nieuwe snelheid in de gemiddelde snelheid (rest is de vorige schatting)
GLADDING = 0.5


@dataclass(slots=True)
class _Spoor:
    persoon: Persoon
    laatst: int
    # Verplaatsing van het midden in pixels per frame
    snelheid: tuple[float, float] = (0.0, 0.0)
    gemist: int = 0

    def voorspel(self, frame: int) -> Persoon:
        n = frame - self.laatst
        return self.persoon.verschuif(self.snelheid[0] * n, self.snelheid[1] * n)


class Tracker:
    def __init__(self) -> None:
        self._sporen: dict[int, _Spoor] = {}
        self._volgend = 1

    def voorspel(self, frame: int) -> dict[int, Persoon]:
        """Frame zonder detectie: elke persoon schuift door met zijn laatst bekende snelheid."""
        return {i: s.voorspel(frame) for i, s in self._sporen.items()}

    def bijwerken(self, frame: int, detecties: list[Persoon]) -> dict[int, Persoon]:
        """Koppelt detecties aan bestaande sporen (grootste overlap eerst) en maakt nieuwe aan."""
        voorspeld = self.voorspel(frame)
        paren = sorted(
            (
                (voorspeld[i].box.iou(d.box), i, k)
                for i in voorspeld
                for k, d in enumerate(detecties)
            ),
            reverse=True,
        )
        gekoppeld: dict[int, int] = {}
        for overlap, i, k in paren:
            if overlap >= MIN_OVERLAP and i not in gekoppeld and k not in gekoppeld.values():
                gekoppeld[i] = k
        for i, k in gekoppeld.items():
            self._verwerk(self._sporen[i], frame, detecties[k])
        for k, detectie in enumerate(detecties):
            if k not in gekoppeld.values():
                self._sporen[self._volgend] = _Spoor(detectie, frame)
                self._volgend += 1
        for i in [i for i in voorspeld if i not in gekoppeld]:
            self._sporen[i].gemist += 1
            if self._sporen[i].gemist > MAX_GEMIST:
                del self._sporen[i]
        return {i: s.voorspel(frame) for i, s in self._sporen.items()}

    @staticmethod
    def _verwerk(spoor: _Spoor, frame: int, detectie: Persoon) -> None:
        """Werkt een spoor bij met een nieuwe detectie en schat de snelheid opnieuw."""
        n = frame - spoor.laatst
        (x0, y0), (x1, y1) = spoor.persoon.box.midden, detectie.box.midden
        vx, vy = spoor.snelheid
        spoor.snelheid = (
            vx + GLADDING * ((x1 - x0) / n - vx),
            vy + GLADDING * ((y1 - y0) / n - vy),
        )
        spoor.persoon, spoor.laatst, spoor.gemist = detectie, frame, 0
