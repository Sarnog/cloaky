"""Afspeelbalk onder het beeld: knoppen, snelheid en voortgangsbalk, met de afspeellogica."""

from collections.abc import Callable, Generator, Iterator

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QWidget,
)

from cloaky import teksten
from cloaky.gui.pictogrammen import Pictogram, pictogram
from cloaky.gui.tijd import lees_tijd, tijd
from cloaky.kern.bron import Beeld, Bron

# Wachttijd (ms) na de laatste beweging van de voortgangsbalk voor er gezocht wordt
ZOEK_VERTRAGING_MS = 40
# Het afspelen tekent hooguit zo vaak per seconde
MIN_INTERVAL_MS = 33
# Grootte van de pictogrammen op de afspeelknoppen (de knoppen zelf: thema.qss)
PICTOGRAM_PX = 22


def _knop(soort: Pictogram, tip: str, actie: Callable[[], None] | None) -> QPushButton:
    """Een afspeelknop met pictogram; alle knoppen hebben dezelfde maat (thema.qss)."""
    knop = QPushButton()
    knop.setIcon(pictogram(soort))
    knop.setIconSize(QSize(PICTOGRAM_PX, PICTOGRAM_PX))
    knop.setToolTip(tip)
    knop.setObjectName("transport")
    if actie:
        knop.clicked.connect(actie)
    return knop


class Afspeelbalk(QWidget):
    # Na elk getoond frame (afspelen of zoeken): het beeld moet opnieuw getekend worden
    frame_getoond = Signal()

    def __init__(self) -> None:
        super().__init__()
        # De getoonde bron, het nummer van het getoonde frame en dat (ongeblurde) frame zelf
        self.bron: Bron | None = None
        self.nummer = 0
        self.beeld: Beeld | None = None
        self.lus = QAction(teksten.MENU_LUS, self, checkable=True)
        # Lopende frames-generator; richting 1 is vooruit, -1 achteruit
        self._stroom: Iterator[tuple[int, Beeld]] | None = None
        self._richting = 1
        # Op hoge snelheid slaat het afspelen frames over om de timer niet te overbelasten
        self._stap = 1
        self._speel = _knop(Pictogram.SPEEL, teksten.TIP_SPEEL, None)
        self._speel.setShortcut(QKeySequence(Qt.Key.Key_Space))
        self._speel_terug = _knop(Pictogram.ACHTERUIT, teksten.TIP_SPEEL_TERUG, None)
        self._speel_terug.setShortcut(QKeySequence("Shift+Space"))
        self._snelheid_keuze = QComboBox()
        self._snelheid_keuze.setToolTip(teksten.TIP_SNELHEID)
        for factor, naam in teksten.SNELHEDEN:
            self._snelheid_keuze.addItem(naam, factor)
        self._snelheid_keuze.setMinimumWidth(80)
        self._snelheid_keuze.setCurrentIndex(self._snelheid_keuze.findData(1.0))
        self._schuif = QSlider(Qt.Orientation.Horizontal)
        self._tijd = QLabel()
        self._timer = QTimer(self)
        # Tijdens slepen van de balk wordt pas gezocht als de muis even stilstaat, anders
        # decodeert elke tussenstap een heel stuk video en loopt de balk achter de muis aan
        self._zoektimer = QTimer(self, singleShot=True, interval=ZOEK_VERTRAGING_MS)
        self._bouw_indeling()

        self._timer.timeout.connect(self._volgend)
        self._speel.clicked.connect(lambda: self.wissel_afspelen(1))
        self._speel_terug.clicked.connect(lambda: self.wissel_afspelen(-1))
        self._schuif.valueChanged.connect(self._balk_verplaatst)
        self._snelheid_keuze.currentIndexChanged.connect(self._pas_snelheid_toe)
        self._zoektimer.timeout.connect(lambda: self.zoek(self._schuif.value()))

    def _bouw_indeling(self) -> None:
        balk = QHBoxLayout(self)
        balk.setContentsMargins(0, 0, 0, 0)
        # Naar begin, 10 s terug, 1 frame terug, afspelen, 1 frame vooruit, 10 s vooruit, einde
        for soort, tip, actie in (
            (Pictogram.BEGIN, teksten.TIP_BEGIN, lambda: self.spring_relatief(-self.nummer)),
            (Pictogram.TERUG_GROOT, teksten.TIP_TERUG_GROOT, lambda: self.spring_seconden(-10)),
            (Pictogram.STAP_TERUG, teksten.TIP_TERUG, lambda: self.spring_relatief(-1)),
        ):
            balk.addWidget(_knop(soort, tip, actie))
        balk.addWidget(self._speel_terug)
        balk.addWidget(self._speel)
        for soort, tip, actie in (
            (Pictogram.STAP_VOORUIT, teksten.TIP_VOORUIT, lambda: self.spring_relatief(1)),
            (Pictogram.VOORUIT_GROOT, teksten.TIP_VOORUIT_GROOT, lambda: self.spring_seconden(10)),
            (
                Pictogram.EINDE,
                teksten.TIP_EINDE,
                lambda: self.spring_relatief(self.laatste_frame),
            ),
        ):
            balk.addWidget(_knop(soort, tip, actie))
        balk.addWidget(self._snelheid_keuze)
        balk.addWidget(self._schuif, stretch=1)
        balk.addWidget(self._tijd)

    def vul_menu(self, menu: QMenu) -> None:
        """Sneltoetsen voor het zoeken: zelfde acties als de knoppen."""
        for tekst, toets, actie in (
            (teksten.TIP_TERUG, "Left", lambda: self.spring_relatief(-1)),
            (teksten.TIP_VOORUIT, "Right", lambda: self.spring_relatief(1)),
            (teksten.TIP_TERUG_GROOT, "Shift+Left", lambda: self.spring_seconden(-10)),
            (teksten.TIP_VOORUIT_GROOT, "Shift+Right", lambda: self.spring_seconden(10)),
            (teksten.TIP_BEGIN, "Home", lambda: self.spring_relatief(-self.nummer)),
            (teksten.TIP_EINDE, "End", lambda: self.spring_relatief(self.laatste_frame)),
            (teksten.MENU_SNELHEID_OMLAAG, "[", lambda: self._wissel_snelheid(-1)),
            (teksten.MENU_SNELHEID_OMHOOG, "]", lambda: self._wissel_snelheid(1)),
        ):
            menu.addAction(tekst, QKeySequence(toets), actie)

    def vul_menu_tijd(self, menu: QMenu) -> None:
        """Springen naar een tijd of frame, en de lus."""
        menu.addAction(teksten.MENU_SPRING_TIJD, QKeySequence("Ctrl+G"), self._vraag_tijd)
        menu.addAction(teksten.MENU_SPRING_FRAME, QKeySequence("Ctrl+Shift+G"), self._vraag_frame)
        menu.addAction(self.lus)

    @property
    def laatste_frame(self) -> int:
        return self.bron.aantal - 1 if self.bron else 0

    @property
    def spelend(self) -> bool:
        return self._timer.isActive()

    def zet_bron(self, bron: Bron) -> None:
        """Toont een andere bron vanaf het begin."""
        self._schuif.blockSignals(True)
        self._schuif.setRange(0, max(bron.aantal - 1, 0))
        self._schuif.setValue(0)
        self._schuif.blockSignals(False)
        self.bron = bron
        self.zoek(0)

    def stop(self) -> None:
        """Pauzeert en sluit de generator: achteruit heeft een thread die de bron nog gebruikt."""
        self.pauzeer()
        if isinstance(self._stroom, Generator):
            self._stroom.close()
        self._stroom = None

    def zoek(self, nummer: int) -> None:
        """Springt naar een frame en toont dat; sleep je de balk, dan pauzeert het afspelen."""
        if self.bron is None:
            return
        self.pauzeer()
        self._zet_stroom(nummer, 1)
        self._volgend()

    def spring_relatief(self, frames: int) -> None:
        """Springt `frames` frames vooruit of terug, binnen de video."""
        if self.bron is not None:
            self.zoek(min(max(self.nummer + frames, 0), self.laatste_frame))

    def spring_seconden(self, seconden: float) -> None:
        if self.bron is not None:
            self.spring_relatief(round(seconden * self.bron.fps))

    def wissel_afspelen(self, richting: int = 1) -> None:
        """Speelt af in `richting` (1 vooruit, -1 achteruit); dezelfde knop nog eens pauzeert."""
        if self.bron is None:
            return
        if self.spelend and richting == self._richting:
            self.pauzeer()
            return
        self._pas_snelheid_toe()
        # Het getoonde frame is al geweest: de generator begint bij het eerstvolgende
        self._zet_stroom(self.nummer + richting * self._stap, richting, self._stap)
        self._timer.start()
        self._zet_speelknoppen(richting)

    def pauzeer(self) -> None:
        self._timer.stop()
        self._zet_speelknoppen(0)

    def _balk_verplaatst(self) -> None:
        self.pauzeer()
        self._zoektimer.start()

    def _zet_stroom(self, nummer: int, richting: int, stap: int = 1) -> None:
        """Maakt de generator die bij `nummer` begint en telkens `stap` frames verder gaat."""
        if self.bron is None:
            return
        if isinstance(self._stroom, Generator):
            self._stroom.close()
        self._richting = richting
        # Achteruit staan de snelheden als negatief getal in de keuzelijst (-2x)
        voorteken = "-" if richting < 0 else ""
        for rij, (_, naam) in enumerate(teksten.SNELHEDEN):
            self._snelheid_keuze.setItemText(rij, voorteken + naam)
        self._stroom = (
            self.bron.frames(nummer, stap) if richting > 0 else self.bron.achteruit(nummer, stap)
        )

    def _vraag_tijd(self) -> None:
        if self.bron is None:
            return
        tekst, ok = QInputDialog.getText(
            self,
            teksten.SPRING_TIJD_TITEL,
            teksten.SPRING_TIJD_VRAAG,
            text=tijd(self.nummer / self.bron.fps),
        )
        if ok and (seconden := lees_tijd(tekst)) is not None:
            self.zoek(min(round(seconden * self.bron.fps), self.laatste_frame))

    def _vraag_frame(self) -> None:
        if self.bron is None:
            return
        nummer, ok = QInputDialog.getInt(
            self,
            teksten.SPRING_FRAME_TITEL,
            teksten.SPRING_FRAME_VRAAG.format(frames=self.bron.aantal),
            self.nummer + 1,
            1,
            self.bron.aantal,
        )
        if ok:
            self.zoek(nummer - 1)

    def _wissel_snelheid(self, richting: int) -> None:
        keuze = self._snelheid_keuze
        keuze.setCurrentIndex(min(max(keuze.currentIndex() + richting, 0), keuze.count() - 1))

    def _pas_snelheid_toe(self) -> None:
        """Zet timer en frame-overslag voor de gekozen snelheid (ook tijdens het afspelen)."""
        if self.bron is None:
            return
        gewenst = 1000 / (self.bron.fps * self._snelheid_keuze.currentData())
        # Sneller dan ~30 beelden per seconde tekenen heeft geen zin: dan frames overslaan
        interval = max(gewenst, MIN_INTERVAL_MS)
        stap = max(round(interval / gewenst), 1)
        self._timer.setInterval(round(interval))
        if stap != self._stap and self.spelend:
            # De generator slaat de frames over: bij een andere snelheid een nieuwe maken
            self._zet_stroom(self.nummer + self._richting * stap, self._richting, stap)
        self._stap = stap

    def _volgend(self) -> None:
        if self._stroom is None or self.bron is None:
            return
        volgend = next(self._stroom, None)
        if volgend is None:
            if self.lus.isChecked() and self.spelend:
                start = 0 if self._richting > 0 else self.laatste_frame
                self._zet_stroom(start, self._richting, self._stap)
                self._volgend()
                return
            self.pauzeer()
            return
        self.nummer, self.beeld = volgend
        self._schuif.blockSignals(True)
        self._schuif.setValue(self.nummer)
        self._schuif.blockSignals(False)
        self._tijd.setText(
            teksten.TIJD.format(
                nu=tijd(self.nummer / self.bron.fps),
                totaal=tijd(self.bron.aantal / self.bron.fps),
                frame=self.nummer + 1,
                frames=self.bron.aantal,
            )
        )
        self.frame_getoond.emit()

    def _zet_speelknoppen(self, richting: int) -> None:
        """De knop van de speelrichting wordt een pauzeknop; richting 0 is stilstaan."""
        for knop, soort, naar in (
            (self._speel, Pictogram.SPEEL, 1),
            (self._speel_terug, Pictogram.ACHTERUIT, -1),
        ):
            spelend = richting == naar
            knop.setIcon(pictogram(Pictogram.PAUZE if spelend else soort))
            knop.setProperty("pauze", spelend)
