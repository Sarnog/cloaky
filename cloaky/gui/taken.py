"""Zware taken (analyse, export) op een aparte thread, met voortgang en annuleren."""

from collections.abc import Callable
from time import perf_counter

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QLabel, QMainWindow, QMessageBox, QProgressBar, QPushButton

from cloaky import teksten
from cloaky.gui.werker import Werker
from cloaky.kern.analyse import Voortgang

# Breedte van de voortgangsbalk in de statusbalk
VOORTGANG_BREEDTE = 220
# Tekst op de balk zodra er voortgang is (tot dan staat er "Model laden…")
VOORTGANG_FORMAAT = "%p%"


class Taken(QObject):
    # Een taak begint of is afgelopen (klaar, geannuleerd of mislukt)
    veranderd = Signal()

    def __init__(self, venster: QMainWindow) -> None:
        super().__init__(venster)
        self._venster = venster
        self._werker: Werker | None = None
        self._start = 0.0
        # Laatst gemeten verwerkingssnelheid van de lopende of laatste taak (frames per seconde)
        self.snelheid = 0.0
        self.prestatie = teksten.GEEN_PRESTATIE
        self._voortgang = QProgressBar()
        self._annuleer = QPushButton(teksten.ANNULEREN)
        self._annuleer.setToolTip(teksten.TIP_ANNULEREN)
        self._annuleer.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        self._annuleer.clicked.connect(self.stop)
        self._meting = QLabel(self.prestatie)
        # Vaste widgets: gewone statusbalk-widgets verdwijnen zodra er een melding getoond wordt,
        # en dan zou de voortgang en de knop Annuleren tijdens een taak onzichtbaar zijn
        status = venster.statusBar()
        # Vaste breedte: de melding (Analyseren: frame ...) staat links en mag er niet achter vallen
        self._voortgang.setFixedWidth(VOORTGANG_BREEDTE)
        status.addPermanentWidget(self._voortgang)
        status.addPermanentWidget(self._annuleer)
        status.addPermanentWidget(self._meting)
        self._zet_zichtbaar()

    @property
    def bezig(self) -> bool:
        return self._werker is not None

    def zet_prestatie(self, apparaat: str) -> None:
        """Toont op welk apparaat en hoe snel de laatste analyse liep."""
        self.prestatie = teksten.PRESTATIE.format(apparaat=apparaat, fps=self.snelheid)
        self._meting.setText(self.prestatie)

    def start(
        self, taak: Callable[[Voortgang], object], melding: str, klaar: Callable[..., None]
    ) -> None:
        """Start een zware taak; annuleren geeft None terug en wordt netjes afgehandeld."""
        self._start = perf_counter()
        self._voortgang.setRange(0, 0)
        self._voortgang.setFormat(teksten.MODEL_LADEN)
        self._annuleer.setEnabled(True)
        werker = Werker(taak)
        werker.voortgang.connect(lambda g, t: self._meld(melding, g, t))
        werker.klaar.connect(lambda uitkomst: klaar(uitkomst) if uitkomst else self._geannuleerd())
        werker.mislukt.connect(
            lambda fout: QMessageBox.critical(self._venster, teksten.FOUT_TITEL, fout)
        )
        werker.finished.connect(self._klaar)
        self._werker = werker
        self._zet_zichtbaar()
        self.veranderd.emit()
        werker.start()

    def stop(self) -> None:
        """Vraagt de lopende taak te stoppen; die doet dat bij het volgende frame."""
        if self._werker:
            self._werker.requestInterruption()
            self._annuleer.setEnabled(False)
            self._venster.statusBar().showMessage(teksten.STOPPEN)

    def wacht(self) -> None:
        """Stopt een lopende taak en wacht tot de thread klaar is, voor het sluiten."""
        if self._werker:
            self._werker.requestInterruption()
            self._werker.wait()

    def _meld(self, melding: str, gedaan: int, totaal: int) -> None:
        if self._voortgang.maximum() == 0:
            # Eerste melding: het model is geladen. De snelheid telt vanaf nu, niet de laadtijd.
            self._start = perf_counter()
            self._voortgang.setFormat(VOORTGANG_FORMAAT)
        elapsed = perf_counter() - self._start
        self.snelheid = gedaan / elapsed if elapsed > 0 else 0.0
        self._voortgang.setRange(0, totaal)
        self._voortgang.setValue(gedaan)
        self._venster.statusBar().showMessage(
            melding.format(gedaan=gedaan, totaal=totaal, fps=self.snelheid)
        )

    def _geannuleerd(self) -> None:
        self._venster.statusBar().showMessage(teksten.GEANNULEERD, 5000)

    def _klaar(self) -> None:
        self._werker = None
        self._zet_zichtbaar()
        self.veranderd.emit()

    def _zet_zichtbaar(self) -> None:
        self._voortgang.setVisible(self.bezig)
        self._annuleer.setVisible(self.bezig)
