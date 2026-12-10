"""Controle voor het exporteren: personen die waarschijnlijk een vergissing zijn of mislukken."""

from dataclasses import dataclass
from enum import Enum

from cloaky.kern.analyse import Analyse

# Een spoor korter dan dit (seconden) is vaak een misser van het model
KORT_S = 1.0
# Een spoor met een gemiddelde zekerheid onder dit is onbetrouwbaar
LAAG = 0.5


class Reden(Enum):
    KORT = "kort"
    ONZEKER = "onzeker"


@dataclass(frozen=True)
class Twijfel:
    persoon_id: int
    # Eerste frame van het spoor, om er in de app heen te springen
    frame: int
    reden: Reden


def controleer(analyse: Analyse, fps: float) -> list[Twijfel]:
    """De sporen die kort of onzeker zijn, op volgorde van voorkomen."""
    frames: dict[int, list[int]] = {}
    zekerheid: dict[int, list[float]] = {}
    for frame, personen in sorted(analyse.per_frame.items()):
        for i, persoon in personen.items():
            frames.setdefault(i, []).append(frame)
            zekerheid.setdefault(i, []).append(persoon.zekerheid)
    twijfels = []
    for i, lijst in frames.items():
        if len(lijst) < KORT_S * fps:
            twijfels.append(Twijfel(i, lijst[0], Reden.KORT))
        elif sum(zekerheid[i]) / len(lijst) < LAAG:
            twijfels.append(Twijfel(i, lijst[0], Reden.ONZEKER))
    return sorted(twijfels, key=lambda t: t.frame)
