"""Zware taken (analyse, export) op een aparte thread, zodat het venster bruikbaar blijft."""

import logging
from collections.abc import Callable

from PySide6.QtCore import QThread, Signal

from cloaky.kern.analyse import Voortgang


class Werker(QThread):
    voortgang = Signal(int, int)
    klaar = Signal(object)
    mislukt = Signal(str)

    def __init__(self, taak: Callable[[Voortgang], object]) -> None:
        super().__init__()
        self._taak = taak

    def run(self) -> None:
        try:
            self.klaar.emit(self._taak(self._meld))
        except Exception as fout:
            logging.exception("Taak mislukt")
            self.mislukt.emit(str(fout))

    def _meld(self, gedaan: int, totaal: int) -> bool:
        """Geeft voortgang door en False terug zodra de gebruiker annuleert."""
        self.voortgang.emit(gedaan, totaal)
        return not self.isInterruptionRequested()
