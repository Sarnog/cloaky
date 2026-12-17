"""Controle voor het exporteren: sporen die kort, onzeker of ongeblurd zijn."""

from dataclasses import dataclass
from enum import Enum

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Blurkeuze, Modus

# Een spoor korter dan dit (seconden) is vaak een misser van het model
KORT_S = 1.0
# Een spoor met een gemiddelde zekerheid onder dit is onbetrouwbaar
LAAG = 0.5


class Reden(Enum):
    KORT = "kort"
    ONZEKER = "onzeker"
    # Staat op niet blurren: zonder deze waarschuwing blijft zo iemand ongemerkt herkenbaar (AVG)
    ONGEBLURD = "ongeblurd"


@dataclass(frozen=True)
class Twijfel:
    persoon_id: int
    # Eerste frame van het spoor, om er in de app heen te springen
    frame: int
    reden: Reden


def controleer(analyse: Analyse, fps: float, keuze: Blurkeuze) -> list[Twijfel]:
    """De sporen die kort, onzeker of ongeblurd zijn, op volgorde van voorkomen."""
    frames: dict[int, list[int]] = {}
    zekerheid: dict[int, list[float]] = {}
    for frame, personen in sorted(analyse.per_frame.items()):
        for i, persoon in personen.items():
            frames.setdefault(i, []).append(frame)
            zekerheid.setdefault(i, []).append(persoon.zekerheid)
    twijfels = []
    for i, lijst in frames.items():
        # Een spoor met een eigen blurwissel is bewust deels scherp en telt niet als vergeten
        if keuze.modus(i, lijst[0]) is Modus.GEEN and not keuze.wissels.get(i):
            twijfels.append(Twijfel(i, lijst[0], Reden.ONGEBLURD))
        elif len(lijst) < KORT_S * fps:
            twijfels.append(Twijfel(i, lijst[0], Reden.KORT))
        elif sum(zekerheid[i]) / len(lijst) < LAAG:
            twijfels.append(Twijfel(i, lijst[0], Reden.ONZEKER))
    return sorted(twijfels, key=lambda t: t.frame)
