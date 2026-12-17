"""Afspeelbalk onder het beeld: knoppen, snelheid en voortgangsbalk, met de afspeellogica."""

from collections.abc import Callable, Generator, Iterator

from PySide6.QtCore import QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QKeySequence, QPalette
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QPushButton,
    QSlider,
    QWidget,
)

from cloaky import teksten
from cloaky.gui.pictogrammen import GROEN, GROEN_ZACHT, ROOD, ROOD_ZACHT, Pictogram, pictogram
from cloaky.gui.tijd import lees_tijd, tijd
from cloaky.kern.bron import Beeld, Bron

# Wachttijd (ms) na de laatste beweging van de voortgangsbalk voor er gezocht wordt
ZOEK_VERTRAGING_MS = 40
# Het afspelen tekent hooguit zo vaak per seconde
MIN_INTERVAL_MS = 33
# Grootte van de pictogrammen op de afspeelknoppen (de knoppen zelf: thema.qss)
PICTOGRAM_PX = 22
# Snelheidsschuif: bereik in tienden (16x), en de breedte van schuif en tekst
MAX_SNELHEID = 160
SCHUIF_BREEDTE = 130
TEKST_BREEDTE = 52
NORMAAL_BREEDTE = 44
# Eigenschap van knoppen met een pictogram in de tekstkleur van het thema
THEMAKNOP = "pictogram"


def _knop(
    soort: Pictogram, tip: str, actie: Callable[[], None] | None, kleur: QColor | None = None
) -> QPushButton:
    """Een afspeelknop met pictogram; alle knoppen hebben dezelfde maat (thema.qss)."""
    knop = QPushButton()
    knop.setIcon(pictogram(soort, kleur))
    if kleur is None:
        # Onthouden om het pictogram opnieuw te tekenen als het thema wisselt
        knop.setProperty(THEMAKNOP, soort)
    knop.setIconSize(QSize(PICTOGRAM_PX, PICTOGRAM_PX))
    knop.setToolTip(tip)
    knop.setObjectName("transport")
    if actie:
        knop.clicked.connect(actie)
    return knop


def _rgb(kleur: QColor) -> tuple[int, int, int]:
    return kleur.red(), kleur.green(), kleur.blue()


def _snelheidskleur(factor: float, achteruit: bool) -> QColor:
    """Groen (vooruit) of rood (achteruit); hoe sneller, hoe voller de kleur."""
    zacht, vol = (ROOD_ZACHT, ROOD) if achteruit else (GROEN_ZACHT, GROEN)
    deel = min(max((factor - 1) / (MAX_SNELHEID / 10 - 1), 0.0), 1.0)
    return QColor(*(round(z + (v - z) * deel) for z, v in zip(_rgb(zacht), _rgb(vol), strict=True)))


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
        self._speel = _knop(Pictogram.SPEEL, teksten.TIP_SPEEL, None, GROEN)
        self._speel.setShortcut(QKeySequence(Qt.Key.Key_Space))
        self._speel_terug = _knop(Pictogram.ACHTERUIT, teksten.TIP_SPEEL_TERUG, None, ROOD)
        self._speel_terug.setShortcut(QKeySequence("Shift+Space"))
        # Snelheidsschuif in tienden van de normale snelheid: 0 (midden) is 1x, links achteruit
        # (rood), rechts vooruit (groen), -16x tot 16x
        self._snelheid_schuif = QSlider(Qt.Orientation.Horizontal)
        self._snelheid_schuif.setRange(-MAX_SNELHEID, MAX_SNELHEID)
        self._snelheid_schuif.setToolTip(teksten.TIP_SNELHEID)
        self._snelheid_schuif.setFixedWidth(SCHUIF_BREEDTE)
        self._normaal = QPushButton(teksten.KNOP_NORMAAL)
        self._normaal.setToolTip(teksten.TIP_NORMAAL)
        self._normaal_terug = QPushButton(teksten.KNOP_NORMAAL_TERUG)
        self._normaal_terug.setToolTip(teksten.TIP_NORMAAL_TERUG)
        for knop in (self._normaal, self._normaal_terug):
            knop.setFixedWidth(NORMAAL_BREEDTE)
        self._snelheid_tekst = QLabel()
        self._snelheid_tekst.setObjectName("snelheid")
        self._snelheid_tekst.setMinimumWidth(TEKST_BREEDTE)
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
        self._snelheid_schuif.valueChanged.connect(self._snelheid_gewijzigd)
        self._normaal.clicked.connect(lambda: self._normale_snelheid(1))
        self._normaal_terug.clicked.connect(lambda: self._normale_snelheid(-1))
        self._toon_snelheid()
        self._zoektimer.timeout.connect(lambda: self.zoek(self._schuif.value()))

    def changeEvent(self, event: QEvent) -> None:
        """Bij een themawissel krijgen de pictogrammen in tekstkleur de nieuwe kleur."""
        if event.type() == QEvent.Type.PaletteChange:
            for knop in self.findChildren(QPushButton):
                if soort := knop.property(THEMAKNOP):
                    knop.setIcon(pictogram(soort))
        super().changeEvent(event)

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
        # Schuif met de snelheid ernaast, daaronder -1x en 1x voor direct normaal tempo
        snelheid = QGridLayout()
        snelheid.setContentsMargins(0, 0, 0, 0)
        snelheid.setSpacing(2)
        snelheid.addWidget(self._snelheid_schuif, 0, 0, 1, 2)
        snelheid.addWidget(self._snelheid_tekst, 0, 2)
        snelheid.addWidget(self._normaal_terug, 1, 0)
        snelheid.addWidget(self._normaal, 1, 1)
        balk.addLayout(snelheid)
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

    def sleep_naar(self, nummer: int) -> None:
        """Zoals de voortgangsbalk verslepen: pauzeert en zoekt pas als de muis even stilstaat."""
        self._schuif.setValue(nummer)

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
        # Een knop zet de schuif aan zijn kant; de schuif bepaalt dan zelf de snelheid
        self._zet_snelheid_richting(richting)
        self._pas_snelheid_toe()
        # Het getoonde frame is al geweest: de generator begint bij het eerstvolgende
        self._zet_stroom(self.nummer + richting * self._stap, richting, self._stap)
        # Direct het eerste beeld tonen; wachten op de eerste timertik geeft merkbare vertraging
        self._timer.start()
        self._zet_speelknoppen(richting)
        self._volgend()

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

    @property
    def _factor(self) -> float:
        """De gekozen snelheid zonder richting: de schuif in het midden is de normale snelheid."""
        return abs(self._snelheid_schuif.value()) / 10 or 1.0

    def _wissel_snelheid(self, richting: int) -> None:
        """Een hele stap sneller (1) of langzamer (-1), in de richting van de schuif."""
        schuif = self._snelheid_schuif
        achteruit = schuif.value() < 0
        schuif.setValue(schuif.value() + (-richting if achteruit else richting) * 10)

    def _zet_snelheid_richting(self, richting: int) -> None:
        """Zet de schuif aan de kant van `richting` met dezelfde snelheid."""
        schuif = self._snelheid_schuif
        if (schuif.value() < 0) != (richting < 0):
            schuif.blockSignals(True)
            schuif.setValue(
                round(self._factor * 10) * richting if richting < 0 else abs(schuif.value())
            )
            schuif.blockSignals(False)
            self._toon_snelheid()

    def _normale_snelheid(self, richting: int) -> None:
        """Normaal tempo (1x of -1x) in de gekozen richting, ongeacht de huidige richting."""
        self._snelheid_schuif.setValue(-10 if richting < 0 else 0)
        # Speelt het al, dan wisselt de schuif zelf van richting; anders start het nu
        if not self.spelend:
            self.wissel_afspelen(richting)

    def _snelheid_gewijzigd(self) -> None:
        """De schuif is verplaatst: toon de snelheid en pas het afspelen aan, ook van richting."""
        self._toon_snelheid()
        richting = -1 if self._snelheid_schuif.value() < 0 else 1
        if self.spelend and richting != self._richting:
            self.wissel_afspelen(richting)
        else:
            self._pas_snelheid_toe()

    def _toon_snelheid(self) -> None:
        """Toont de snelheid met teken (-2x achteruit) en kleurt hem groen of rood."""
        waarde = self._snelheid_schuif.value()
        tekst = f"{self._factor:g}x".replace(".", ",")
        achteruit = waarde < 0
        self._snelheid_tekst.setText(("-" if achteruit else "") + tekst)
        palet = self._snelheid_tekst.palette()
        palet.setColor(QPalette.ColorRole.WindowText, _snelheidskleur(self._factor, achteruit))
        self._snelheid_tekst.setPalette(palet)

    def _pas_snelheid_toe(self) -> None:
        """Zet timer en frame-overslag voor de gekozen snelheid (ook tijdens het afspelen)."""
        if self.bron is None:
            return
        gewenst = 1000 / (self.bron.fps * self._factor)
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
            # Vooruit is groen, achteruit rood; ook als pauzeknop
            knop.setIcon(
                pictogram(Pictogram.PAUZE if spelend else soort, GROEN if naar > 0 else ROOD)
            )
            knop.setProperty("pauze", spelend)
