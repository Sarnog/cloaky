"""Zware taken (analyse, export) op een eigen thread, met voortgang en annuleren."""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from cloaky.kern.analyse import Voortgang


class Status(Enum):
    BEZIG = "bezig"
    KLAAR = "klaar"
    GEANNULEERD = "geannuleerd"
    MISLUKT = "mislukt"


@dataclass
class Taak:
    soort: str
    gedaan: int = 0
    totaal: int = 0
    status: Status = Status.BEZIG
    # Bij MISLUKT de foutmelding; bij KLAAR wat de taak teruggaf (bv. de naam van de uitvoer)
    uitkomst: str = ""
    stop: threading.Event = field(default_factory=threading.Event, repr=False)

    def als_dict(self) -> dict[str, Any]:
        """Wat de pagina van de taak moet weten."""
        return {
            "soort": self.soort,
            "gedaan": self.gedaan,
            "totaal": self.totaal,
            "status": self.status.value,
            "uitkomst": self.uitkomst,
        }

    def meld(self, gedaan: int, totaal: int) -> bool:
        """De voortgangsmelding van de kern: False zodra de gebruiker annuleert."""
        self.gedaan, self.totaal = gedaan, totaal
        return not self.stop.is_set()


class Bezig(Exception):
    """Er loopt al een taak: de pc is er maar op berekend om er één tegelijk te doen."""


class Taken:
    """Houdt de lopende (of laatste) taak bij en laat er hooguit één tegelijk lopen."""

    def __init__(self) -> None:
        self.huidig: Taak | None = None
        self._slot = threading.Lock()

    @property
    def bezig(self) -> bool:
        return self.huidig is not None and self.huidig.status is Status.BEZIG

    def start(self, soort: str, werk: Callable[[Voortgang], str | None]) -> Taak:
        """Start `werk` op een eigen thread. Het geeft None terug bij annuleren (zoals in de
        kern), anders een korte uitkomst."""
        with self._slot:
            if self.bezig:
                raise Bezig
            taak = self.huidig = Taak(soort)
        threading.Thread(target=self._draai, args=(taak, werk), daemon=True).start()
        return taak

    def annuleer(self) -> None:
        if self.huidig:
            self.huidig.stop.set()

    def _draai(self, taak: Taak, werk: Callable[[Voortgang], str | None]) -> None:
        try:
            uitkomst = werk(taak.meld)
        except Exception as fout:
            logging.exception("Taak mislukt")
            taak.uitkomst, taak.status = str(fout), Status.MISLUKT
            return
        taak.uitkomst = uitkomst or ""
        taak.status = Status.KLAAR if uitkomst is not None else Status.GEANNULEERD
