"""Hoofdvenster: video met voorvertoning, zijpaneel met personen, afspeelbalk en statusbalk."""

from collections.abc import Callable, Generator, Iterator
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from time import perf_counter

import av
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from cloaky import teksten
from cloaky.gui.over import over_venster
from cloaky.gui.pictogrammen import Pictogram, pictogram
from cloaky.gui.videoweergave import Maskerweergave, Videoweergave
from cloaky.gui.werker import Werker
from cloaky.gui.zijpaneel import Zijpaneel
from cloaky.kern.analyse import Analyse, Voortgang, analyseer, voeg_samen
from cloaky.kern.batch import uitvoerpad, verwerk
from cloaky.kern.blur import Blurkeuze, Modus, blur_frame
from cloaky.kern.bron import Beeld, Bron
from cloaky.kern.controle import controleer
from cloaky.kern.detector import (
    apparaat_keuze,
    extra_detectors,
    gedeelde_detector,
    kies_apparaat,
    rekenapparaten,
    voorlaad,
)
from cloaky.kern.export import SenseTaak, exporteer, exporteer_sense
from cloaky.kern.gebeurtenis import gebeurtenissen, volgende, vorige
from cloaky.kern.masker import Masker, Punt, Vorm
from cloaky.kern.maskervolgen import volg_masker
from cloaky.kern.project import EXTENSIE, Project, Werk, bewaar, laad
from cloaky.kern.rapport import maak_rapport
from cloaky.kern.sense import export_wortel, open_bron, vind_cameras
from cloaky.kern.typen import Soort


def _tijd(seconden: float) -> str:
    return f"{int(seconden) // 60}:{int(seconden) % 60:02d}"


def _lees_tijd(tekst: str) -> float | None:
    """Leest "uu:mm:ss", "mm:ss" of "seconden"; None als het geen tijd is."""
    try:
        seconden = 0.0
        for deel in tekst.strip().replace(",", ".").split(":"):
            seconden = seconden * 60 + float(deel)
    except ValueError:
        return None
    return seconden


# Voor een export met alleen handmatige maskers: geen automatisch gevonden personen
LEGE_ANALYSE = Analyse({}, "-")
# Wachttijd (ms) na de laatste beweging van de voortgangsbalk voor er gezocht wordt
ZOEK_VERTRAGING_MS = 40
# Het afspelen tekent hooguit zo vaak per seconde
MIN_INTERVAL_MS = 33
# Een muisbeweging kleiner dan dit (in beeldpixels) telt als klik, niet als kader om personen
MIN_KADER = 4.0
# Grootte van de pictogrammen op de afspeelknoppen (de knoppen zelf: thema.qss)
PICTOGRAM_PX = 22
# Marge (links, boven, rechts, onder) van de onderbalk, in pixels
STATUS_MARGE = (12, 4, 18, 8)


@dataclass(frozen=True)
class Toestand:
    """Wat je kunt bewerken van één camera, voor ongedaan maken en opnieuw."""

    afwijkend: dict[int, Modus]
    maskers: tuple[Masker, ...]
    wissels: dict[int, frozenset[int]]
    namen: dict[int, str]


# Zoveel stappen kun je ongedaan maken
MAX_STAPPEN = 100


@dataclass
class Sessie:
    """Eén geopende video of camera, met zijn eigen analyse en keuze van personen."""

    pad: Path
    bron: Bron
    titel: str
    analyse: Analyse | None = None
    # Per persoon-id de eigen blurmodus, voor wie niet de standaard volgt
    afwijkend: dict[int, Modus] = field(default_factory=dict)
    # Handmatige maskers en het gekozen masker (index)
    maskers: list[Masker] = field(default_factory=list)
    # Per persoon-id de frames waar de blur wisselt (zie Blurkeuze.wissels)
    wissels: dict[int, frozenset[int]] = field(default_factory=dict)
    # Eigen namen per persoon-id
    namen: dict[int, str] = field(default_factory=dict)
    masker: int | None = None
    # Geschiedenis voor ongedaan maken: toestanden en de huidige positie daarin
    geschiedenis: list["Toestand"] = field(default_factory=list)
    positie: int = 0
    # Eerste en laatste frame van het stuk dat geanalyseerd wordt (None: de hele video)
    stuk: tuple[int, int] | None = None

    @property
    def bewerkt(self) -> bool:
        """Is er iets om te exporteren: een analyse of handmatige maskers?"""
        return self.analyse is not None or bool(self.maskers)


class Hoofdvenster(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(teksten.VENSTERTITEL)
        self.resize(1280, 800)
        # Alle geopende camera's (bij een gewone video er één) en de getoonde daarvan
        self._sessies: list[Sessie] = []
        self._sessie: Sessie | None = None
        # Lopende frames-generator van de afspeler en het getoonde (ongeblurde) frame
        self._stroom: Iterator[tuple[int, Beeld]] | None = None
        # Achtergrondthread die de rekenapparaten ophaalt (zie laad_apparaten)
        self._apparaten_taak: Werker | None = None
        # Afspeelrichting van die generator: 1 vooruit, -1 achteruit
        self._richting = 1
        self._nummer = 0
        self._beeld: Beeld | None = None
        self._werker: Werker | None = None
        self._start = 0.0
        # Laatst gemeten verwerkingssnelheid van de lopende of laatste taak (frames per seconde)
        self._snelheid = 0.0
        self._prestatie = teksten.GEEN_PRESTATIE
        self._namen: list[str] = []
        # Index van het masker waarvan een sleutelframe getekend wordt (None: een nieuw masker)
        self._tekendoel: int | None = None

        self._weergave = Videoweergave()
        self._weergave.setToolTip(teksten.TIP_ZOOM)
        self._zijpaneel = Zijpaneel()
        self._speel = self._transportknop(Pictogram.SPEEL, teksten.TIP_SPEEL, None)
        self._speel.setShortcut(QKeySequence(Qt.Key.Key_Space))
        self._speel_terug = self._transportknop(Pictogram.ACHTERUIT, teksten.TIP_SPEEL_TERUG, None)
        self._speel_terug.setShortcut(QKeySequence("Shift+Space"))
        self._snelheid_keuze = QComboBox()
        self._snelheid_keuze.setToolTip(teksten.TIP_SNELHEID)
        for factor, naam in teksten.SNELHEDEN:
            self._snelheid_keuze.addItem(naam, factor)
        self._snelheid_keuze.setMinimumWidth(80)
        self._snelheid_keuze.setCurrentIndex(self._snelheid_keuze.findData(1.0))
        # Op hoge snelheid slaat het afspelen frames over om de timer niet te overbelasten
        self._stap = 1
        self._schuif = QSlider(Qt.Orientation.Horizontal)
        self._tijd = QLabel()
        self._voortgang = QProgressBar()
        self._annuleer = QPushButton(teksten.ANNULEREN)
        self._annuleer.setToolTip(teksten.TIP_ANNULEREN)
        self._annuleer.setShortcut(QKeySequence(Qt.Key.Key_Escape))
        self._meting = QLabel(self._prestatie)
        self._timer = QTimer(self)
        # Tijdens slepen van de balk wordt pas gezocht als de muis even stilstaat, anders
        # decodeert elke tussenstap een heel stuk video en loopt de balk achter de muis aan
        self._zoektimer = QTimer(self, singleShot=True, interval=ZOEK_VERTRAGING_MS)
        self._bouw_indeling()
        self._bouw_menu()

        self._timer.timeout.connect(self._volgend)
        self._speel.clicked.connect(lambda: self._wissel_afspelen(1))
        self._speel_terug.clicked.connect(lambda: self._wissel_afspelen(-1))
        self._schuif.valueChanged.connect(self._balk_verplaatst)
        self._snelheid_keuze.currentIndexChanged.connect(self._pas_snelheid_toe)
        self._zoektimer.timeout.connect(lambda: self._zoek(self._schuif.value()))
        self._annuleer.clicked.connect(self._stop_taak)
        self._weergave.gekozen.connect(self._kies_personen)
        self._weergave.dubbelgeklikt.connect(self._zijpaneel.wissel_selectie)
        self._weergave.getekend.connect(self._getekend)
        # Verplaatsen is een nieuw sleutelframe op dit frame, net als opnieuw tekenen
        self._weergave.verplaatst.connect(
            lambda punten: self._wijzig_masker(lambda m: m.met_sleutel(self._nummer, punten))
        )
        paneel = self._zijpaneel
        paneel.masker_nieuw.connect(self._masker_nieuw)
        paneel.masker_sleutel.connect(self._masker_sleutel)
        paneel.masker_volg.connect(self._masker_volg)
        paneel.masker_begin.connect(lambda: self._masker_bereik(van=True))
        paneel.masker_einde.connect(lambda: self._masker_bereik(van=False))
        paneel.masker_verwijder.connect(self._masker_verwijder)
        paneel.masker_blurren.connect(self._masker_blurren)
        paneel.masker_gekozen.connect(self._masker_kiezen)
        paneel.apparaat_gekozen.connect(self._apparaat_gekozen)
        paneel.persoon_wissel.connect(self._persoon_wissel)
        paneel.masker_naam.connect(self._masker_naam)
        self._zijpaneel.gewijzigd.connect(self._teken)
        self._zijpaneel.selectie_gewijzigd.connect(self._teken)
        self._zijpaneel.gewijzigd.connect(self._leg_vast)
        self._zijpaneel.stuk_begin.connect(lambda: self._zet_stuk(begin=True))
        self._zijpaneel.stuk_einde.connect(lambda: self._zet_stuk(begin=False))
        self._zijpaneel.stuk_alles.connect(self._wis_stuk)
        self._zijpaneel.spring_naar.connect(self._zoek)
        self._zijpaneel.camera_gekozen.connect(self._activeer)
        self._zijpaneel.analyseer_gevraagd.connect(self._analyseer)
        self._zijpaneel.exporteer_gevraagd.connect(self._exporteer)
        self._zet_status()

    @property
    def _pad(self) -> Path | None:
        return self._sessie.pad if self._sessie else None

    @property
    def _bron(self) -> Bron | None:
        return self._sessie.bron if self._sessie else None

    @property
    def _analyse(self) -> Analyse | None:
        return self._sessie.analyse if self._sessie else None

    def _bouw_indeling(self) -> None:
        balk = QHBoxLayout()
        # Naar begin, 10 s terug, 1 frame terug, afspelen, 1 frame vooruit, 10 s vooruit, einde
        for soort, tip, actie in (
            (Pictogram.BEGIN, teksten.TIP_BEGIN, lambda: self._spring_relatief(-self._nummer)),
            (Pictogram.TERUG_GROOT, teksten.TIP_TERUG_GROOT, lambda: self._spring_seconden(-10)),
            (Pictogram.STAP_TERUG, teksten.TIP_TERUG, lambda: self._spring_relatief(-1)),
        ):
            balk.addWidget(self._transportknop(soort, tip, actie))
        balk.addWidget(self._speel_terug)
        balk.addWidget(self._speel)
        for soort, tip, actie in (
            (Pictogram.STAP_VOORUIT, teksten.TIP_VOORUIT, lambda: self._spring_relatief(1)),
            (Pictogram.VOORUIT_GROOT, teksten.TIP_VOORUIT_GROOT, lambda: self._spring_seconden(10)),
            (
                Pictogram.EINDE,
                teksten.TIP_EINDE,
                lambda: self._spring_relatief(self._laatste_frame),
            ),
        ):
            balk.addWidget(self._transportknop(soort, tip, actie))
        balk.addWidget(self._snelheid_keuze)
        balk.addWidget(self._schuif, stretch=1)
        balk.addWidget(self._tijd)
        links = QVBoxLayout()
        links.addWidget(self._weergave, stretch=1)
        links.addLayout(balk)
        centraal = QHBoxLayout()
        centraal.addLayout(links, stretch=1)
        centraal.addWidget(self._zijpaneel)
        hoofd = QWidget()
        hoofd.setLayout(centraal)
        self.setCentralWidget(hoofd)
        status = self.statusBar()
        # Ruimte rondom de onderbalk en geen sleepvakje in de hoek: alles blijft binnen de marge
        status.setSizeGripEnabled(False)
        status.setContentsMargins(*STATUS_MARGE)
        # Vaste widgets: gewone statusbalk-widgets verdwijnen zodra er een melding getoond wordt,
        # en dan zou de voortgang en de knop Annuleren tijdens een taak onzichtbaar zijn
        status.addPermanentWidget(self._voortgang, stretch=1)
        status.addPermanentWidget(self._annuleer)
        status.addPermanentWidget(self._meting)

    def _bouw_menu(self) -> None:
        bestand = self.menuBar().addMenu(teksten.MENU_BESTAND)
        self._actie_openen = bestand.addAction(
            teksten.MENU_OPENEN, QKeySequence.StandardKey.Open, self._open
        )
        bestand.addAction(teksten.MENU_OPENEN_SENSE, self._open_sense)
        bestand.addSeparator()
        bestand.addAction(
            teksten.MENU_PROJECT_OPENEN, QKeySequence("Ctrl+Shift+O"), self._open_project
        )
        bestand.addAction(
            teksten.MENU_PROJECT_OPSLAAN, QKeySequence.StandardKey.Save, self._bewaar_project
        )
        bestand.addSeparator()
        bestand.addAction(teksten.MENU_EXPORTEREN, QKeySequence("Ctrl+E"), self._exporteer)
        bestand.addAction(teksten.MENU_BATCH, self._batch)
        bestand.addSeparator()
        bestand.addAction(teksten.MENU_AFSLUITEN, self.close)
        bewerken = self.menuBar().addMenu(teksten.MENU_BEWERKEN)
        bewerken.addAction(
            teksten.MENU_ONGEDAAN, QKeySequence.StandardKey.Undo, lambda: self._stap_terug(-1)
        )
        bewerken.addAction(
            teksten.MENU_OPNIEUW, QKeySequence.StandardKey.Redo, lambda: self._stap_terug(1)
        )
        bewerken.addSeparator()
        bewerken.addAction(
            teksten.MENU_BLUR_SELECTIE, QKeySequence("B"), self._zijpaneel.wissel_selectie
        )
        bewerken.addAction(
            teksten.MENU_SELECTIE_WIS,
            QKeySequence("Ctrl+D"),
            lambda: self._zijpaneel.selecteer(set()),
        )
        beeld = self.menuBar().addMenu(teksten.MENU_BEELD)
        beeld.addAction(
            teksten.MENU_INZOOMEN, QKeySequence("Ctrl+="), lambda: self._weergave.zoom_stap(1)
        )
        beeld.addAction(
            teksten.MENU_UITZOOMEN, QKeySequence("Ctrl+-"), lambda: self._weergave.zoom_stap(-1)
        )
        beeld.addAction(
            teksten.MENU_ZOOM_HERSTEL, QKeySequence("Ctrl+0"), self._weergave.herstel_zoom
        )
        self._bouw_afspeelmenu()
        help_menu = self.menuBar().addMenu(teksten.MENU_HELP)
        help_menu.addAction(teksten.MENU_OVER, lambda: over_venster(self, self._prestatie).exec())

    def _bouw_afspeelmenu(self) -> None:
        """Sneltoetsen voor het zoeken: zelfde acties als de knoppen onder het beeld."""
        menu = self.menuBar().addMenu(teksten.MENU_AFSPELEN)
        for tekst, toets, actie in (
            (teksten.TIP_TERUG, "Left", lambda: self._spring_relatief(-1)),
            (teksten.TIP_VOORUIT, "Right", lambda: self._spring_relatief(1)),
            (teksten.TIP_TERUG_GROOT, "Shift+Left", lambda: self._spring_seconden(-10)),
            (teksten.TIP_VOORUIT_GROOT, "Shift+Right", lambda: self._spring_seconden(10)),
            (teksten.TIP_BEGIN, "Home", lambda: self._spring_relatief(-self._nummer)),
            (teksten.TIP_EINDE, "End", lambda: self._spring_relatief(self._laatste_frame)),
            (teksten.MENU_SNELHEID_OMLAAG, "[", lambda: self._wissel_snelheid(-1)),
            (teksten.MENU_SNELHEID_OMHOOG, "]", lambda: self._wissel_snelheid(1)),
        ):
            menu.addAction(tekst, QKeySequence(toets), actie)
        menu.addAction(
            teksten.MENU_VORIGE, QKeySequence("Ctrl+Left"), lambda: self._spring_gebeurtenis(-1)
        )
        menu.addAction(
            teksten.MENU_VOLGENDE, QKeySequence("Ctrl+Right"), lambda: self._spring_gebeurtenis(1)
        )
        menu.addSeparator()
        menu.addAction(teksten.MENU_SPRING_TIJD, QKeySequence("Ctrl+G"), self._vraag_tijd)
        menu.addAction(teksten.MENU_SPRING_FRAME, QKeySequence("Ctrl+Shift+G"), self._vraag_frame)
        self._lus = menu.addAction(teksten.MENU_LUS)
        self._lus.setCheckable(True)

    @staticmethod
    def _transportknop(soort: Pictogram, tip: str, actie: Callable[[], None] | None) -> QPushButton:
        """Een afspeelknop met pictogram; alle knoppen hebben dezelfde maat (thema.qss)."""
        knop = QPushButton()
        knop.setIcon(pictogram(soort))
        knop.setIconSize(QSize(PICTOGRAM_PX, PICTOGRAM_PX))
        knop.setToolTip(tip)
        knop.setObjectName("transport")
        if actie:
            knop.clicked.connect(actie)
        return knop

    @property
    def _laatste_frame(self) -> int:
        return self._bron.aantal - 1 if self._bron else 0

    # --- video openen en afspelen -------------------------------------------------------

    def _open(self) -> None:
        pad, _ = QFileDialog.getOpenFileName(
            self,
            teksten.KIES_VIDEO,
            str(self._pad.parent if self._pad else ""),
            teksten.FILTER_VIDEO,
        )
        if pad:
            self._laad([(Path(pad), Path(pad).name)])

    def _open_sense(self) -> None:
        """Opent alle camera's van een Sense-export (de hele map met Program en Data kiezen)."""
        gekozen = QFileDialog.getExistingDirectory(self, teksten.KIES_SENSE)
        if not gekozen:
            return
        cameras = vind_cameras(Path(gekozen))
        if not cameras:
            QMessageBox.critical(self, teksten.FOUT_TITEL, teksten.FOUT_GEEN_SENSE)
            return
        self._laad(
            [(c.map, f"{export_wortel(c.map).name} · {c.naam}") for c in cameras],
            [c.naam for c in cameras],
        )

    def _bewaar_project(self) -> None:
        if not self._sessie:
            return
        self._onthoud_keuze()
        standaard = self._zijpaneel.keuze()
        pad, _ = QFileDialog.getSaveFileName(
            self,
            teksten.KIES_PROJECT_OPSLAAN,
            str(self._sessie.pad.with_suffix(EXTENSIE) if self._sessie.pad.is_file() else ""),
            teksten.FILTER_PROJECT,
        )
        if not pad:
            return
        werken = [
            Werk(s.pad, s.titel, s.analyse, s.afwijkend, s.maskers, s.wissels, s.namen)
            for s in self._sessies
        ]
        bewaar(
            Project(
                werken,
                self._namen,
                standaard.standaard,
                standaard.achtergrond,
                standaard.sterkte,
                frozenset(s for s, aan in standaard.soorten.items() if aan) | {Soort.PERSOON},
            ),
            Path(pad),
        )
        self.statusBar().showMessage(teksten.KLAAR_PROJECT.format(pad=pad), 8000)

    def _open_project(self) -> None:
        pad, _ = QFileDialog.getOpenFileName(
            self, teksten.KIES_PROJECT_OPEN, "", teksten.FILTER_PROJECT
        )
        if not pad:
            return
        try:
            project = laad(Path(pad))
        except ValueError as fout:
            QMessageBox.critical(self, teksten.FOUT_TITEL, teksten.FOUT_PROJECT.format(reden=fout))
            return
        self._zijpaneel.zet_blur(
            project.standaard, project.achtergrond, project.sterkte, project.soorten
        )
        self._laad([(w.pad, w.titel) for w in project.werken], project.camera_namen, project.werken)

    def _laad(
        self,
        bronnen: list[tuple[Path, str]],
        namen: list[str] | None = None,
        werken: list[Werk] | None = None,
    ) -> None:
        """Opent één of meer bronnen (pad, titel); de eerste wordt getoond.

        Met `werken` (uit een project) komen analyse, keuzes en maskers terug.
        """
        try:
            sessies = [Sessie(pad, open_bron(pad), titel) for pad, titel in bronnen]
        except (av.error.FFmpegError, IndexError, ValueError, OSError) as fout:
            QMessageBox.critical(self, teksten.FOUT_TITEL, teksten.FOUT_OPENEN.format(reden=fout))
            return
        self._pauzeer()
        self._stop_stroom()
        for oud in self._sessies:
            oud.bron.sluit()
        for sessie, werk in zip(sessies, werken or [], strict=False):
            sessie.analyse, sessie.afwijkend, sessie.maskers = (
                werk.analyse,
                werk.afwijkend,
                werk.maskers,
            )
            sessie.wissels, sessie.namen = werk.wissels, werk.namen
        self._sessies, self._sessie = sessies, None
        self._namen = namen or []
        self._zijpaneel.zet_cameras(self._namen)
        for nummer, sessie in enumerate(sessies):
            if sessie.analyse and self._namen:
                self._zijpaneel.markeer_camera(nummer, self._namen[nummer], True)
        self._activeer(0)

    def _onthoud_keuze(self) -> None:
        """Bewaart de persoonskeuzes uit het zijpaneel in de huidige sessie."""
        if self._sessie and self._sessie.analyse:
            self._sessie.afwijkend = self._zijpaneel.afwijkend()
            self._sessie.namen = self._zijpaneel.namen()

    def _activeer(self, nummer: int) -> None:
        """Toont een andere camera; keuze en analyse van de vorige blijven bewaard."""
        self._onthoud_keuze()
        self._sessie = sessie = self._sessies[nummer]
        self._zijpaneel.kies_camera(nummer)
        self.setWindowTitle(f"{sessie.titel} - {teksten.VENSTERTITEL}")
        self._zijpaneel.leeg()
        if sessie.analyse:
            self._zijpaneel.vul(
                sessie.analyse.bereiken(), sessie.bron.fps, sessie.afwijkend, sessie.namen
            )
        self._weergave.herstel_zoom()
        self._wis_stuk() if sessie.stuk is None else self._zet_stuk_tekst(sessie.stuk)
        self._toon_maskers()
        self._schuif.blockSignals(True)
        self._schuif.setRange(0, max(sessie.bron.aantal - 1, 0))
        self._schuif.setValue(0)
        self._schuif.blockSignals(False)
        self._zoek(0)
        self._zet_status()

    def _balk_verplaatst(self) -> None:
        self._pauzeer()
        self._zoektimer.start()

    def _zoek(self, nummer: int) -> None:
        """Springt naar een frame en toont dat; sleep je de balk, dan pauzeert het afspelen."""
        if self._bron is None:
            return
        self._pauzeer()
        self._zet_stroom(nummer, 1)
        self._volgend()

    def _stop_stroom(self) -> None:
        """Sluit de lopende generator: achteruit heeft een thread die de bron nog gebruikt."""
        if isinstance(self._stroom, Generator):
            self._stroom.close()
        self._stroom = None

    def _zet_stroom(self, nummer: int, richting: int, stap: int = 1) -> None:
        """Maakt de generator die bij `nummer` begint en telkens `stap` frames verder gaat."""
        if self._bron is None:
            return
        self._stop_stroom()
        self._richting = richting
        self._toon_snelheden()
        self._stroom = (
            self._bron.frames(nummer, stap) if richting > 0 else self._bron.achteruit(nummer, stap)
        )

    def _toon_snelheden(self) -> None:
        """Achteruit staan de snelheden als negatief getal in de keuzelijst (-2x)."""
        voorteken = "-" if self._richting < 0 else ""
        for rij, (_, naam) in enumerate(teksten.SNELHEDEN):
            self._snelheid_keuze.setItemText(rij, voorteken + naam)

    def _spring_gebeurtenis(self, richting: int) -> None:
        """Naar het volgende of vorige moment waarop iemand of iets begint of eindigt."""
        if not self._sessie:
            return
        frames = gebeurtenissen(self._analyse, self._sessie.maskers)
        doel = (volgende if richting > 0 else vorige)(frames, self._nummer)
        if doel is not None:
            self._zoek(doel)

    # --- ongedaan maken en opnieuw ----------------------------------------------------------

    def _toestand(self) -> Toestand | None:
        if not self._sessie:
            return None
        self._onthoud_keuze()
        s = self._sessie
        return Toestand(dict(s.afwijkend), tuple(s.maskers), dict(s.wissels), dict(s.namen))

    def _leg_vast(self) -> None:
        """Bewaart de huidige toestand als nieuwe stap (identiek aan de vorige: niets doen)."""
        nu = self._toestand()
        if nu is None or not self._sessie:
            return
        s = self._sessie
        if s.geschiedenis and s.geschiedenis[s.positie] == nu:
            return
        # Een nieuwe wijziging na ongedaan maken wist de stappen die nog "opnieuw" konden
        s.geschiedenis = [*s.geschiedenis[: s.positie + 1], nu][-MAX_STAPPEN:]
        s.positie = len(s.geschiedenis) - 1

    def _stap_terug(self, richting: int) -> None:
        """Ongedaan maken (-1) of opnieuw (1)."""
        s = self._sessie
        if not s or not 0 <= s.positie + richting < len(s.geschiedenis):
            return
        s.positie += richting
        toestand = s.geschiedenis[s.positie]
        s.afwijkend, s.maskers = dict(toestand.afwijkend), list(toestand.maskers)
        s.wissels, s.namen = dict(toestand.wissels), dict(toestand.namen)
        if s.masker is not None and s.masker >= len(s.maskers):
            s.masker = None
        self._zijpaneel.leeg()
        if s.analyse:
            self._zijpaneel.vul(s.analyse.bereiken(), s.bron.fps, s.afwijkend, s.namen)
        self._toon_maskers()

    def _spring_relatief(self, frames: int) -> None:
        """Springt `frames` frames vooruit of terug, binnen de video."""
        if self._bron is not None:
            self._zoek(min(max(self._nummer + frames, 0), self._laatste_frame))

    def _spring_seconden(self, seconden: float) -> None:
        if self._bron is not None:
            self._spring_relatief(round(seconden * self._bron.fps))

    def _vraag_tijd(self) -> None:
        if self._bron is None:
            return
        tekst, ok = QInputDialog.getText(
            self,
            teksten.SPRING_TIJD_TITEL,
            teksten.SPRING_TIJD_VRAAG,
            text=_tijd(self._nummer / self._bron.fps),
        )
        if ok and (seconden := _lees_tijd(tekst)) is not None:
            self._zoek(min(round(seconden * self._bron.fps), self._laatste_frame))

    def _vraag_frame(self) -> None:
        if self._bron is None:
            return
        nummer, ok = QInputDialog.getInt(
            self,
            teksten.SPRING_FRAME_TITEL,
            teksten.SPRING_FRAME_VRAAG.format(frames=self._bron.aantal),
            self._nummer + 1,
            1,
            self._bron.aantal,
        )
        if ok:
            self._zoek(nummer - 1)

    def _wissel_snelheid(self, richting: int) -> None:
        keuze = self._snelheid_keuze
        keuze.setCurrentIndex(min(max(keuze.currentIndex() + richting, 0), keuze.count() - 1))

    def _pas_snelheid_toe(self) -> None:
        """Zet timer en frame-overslag voor de gekozen snelheid (ook tijdens het afspelen)."""
        if self._bron is None:
            return
        gewenst = 1000 / (self._bron.fps * self._snelheid_keuze.currentData())
        # Sneller dan ~30 beelden per seconde tekenen heeft geen zin: dan frames overslaan
        interval = max(gewenst, MIN_INTERVAL_MS)
        stap = max(round(interval / gewenst), 1)
        self._timer.setInterval(round(interval))
        if stap != self._stap and self._timer.isActive():
            # De generator slaat de frames over: bij een andere snelheid een nieuwe maken
            self._zet_stroom(self._nummer + self._richting * stap, self._richting, stap)
        self._stap = stap

    def _volgend(self) -> None:
        if self._stroom is None or self._bron is None:
            return
        volgend = next(self._stroom, None)
        if volgend is None:
            if self._lus.isChecked() and self._timer.isActive():
                start = 0 if self._richting > 0 else self._laatste_frame
                self._zet_stroom(start, self._richting, self._stap)
                self._volgend()
                return
            self._pauzeer()
            return
        self._nummer, self._beeld = volgend
        self._schuif.blockSignals(True)
        self._schuif.setValue(self._nummer)
        self._schuif.blockSignals(False)
        self._teken()

    def _wissel_afspelen(self, richting: int = 1) -> None:
        """Speelt af in `richting` (1 vooruit, -1 achteruit); dezelfde knop nog eens pauzeert."""
        if self._bron is None:
            return
        spelend = self._timer.isActive()
        if spelend and richting == self._richting:
            self._pauzeer()
            return
        self._pas_snelheid_toe()
        # Het getoonde frame is al geweest: de generator begint bij het eerstvolgende
        self._zet_stroom(self._nummer + richting * self._stap, richting, self._stap)
        self._timer.start()
        self._zet_speelknoppen(richting)

    def _pauzeer(self) -> None:
        self._timer.stop()
        self._zet_speelknoppen(0)

    def _zet_speelknoppen(self, richting: int) -> None:
        """De knop van de speelrichting wordt een pauzeknop; richting 0 is stilstaan."""
        for knop, soort, naar in (
            (self._speel, Pictogram.SPEEL, 1),
            (self._speel_terug, Pictogram.ACHTERUIT, -1),
        ):
            spelend = richting == naar
            knop.setIcon(pictogram(Pictogram.PAUZE if spelend else soort))
            knop.setProperty("pauze", spelend)

    def _teken(self) -> None:
        """Toont het huidige frame met kaders en (optioneel) de blur van aangevinkte personen."""
        if self._beeld is None or self._bron is None:
            self._weergave.leeg()
            return
        personen = self._analyse.per_frame.get(self._nummer, {}) if self._analyse else {}
        keuze = self._keuze()
        gekozen = self._zijpaneel.geselecteerd()
        beeld = (
            blur_frame(self._beeld, personen, keuze, self._nummer)
            if self._zijpaneel.voorvertoning
            else self._beeld
        )
        # Een kader is rood als die persoon geblurd wordt
        kaders = (
            [
                (
                    p.box,
                    keuze.modus(i, self._nummer) is not Modus.GEEN,
                    self._zijpaneel.naam_van(i),
                    i in gekozen,
                )
                for i, p in personen.items()
            ]
            if self._zijpaneel.kaders
            else []
        )
        self._weergave.toon(beeld, kaders, self._maskers_in_beeld())
        self._tijd.setText(
            teksten.TIJD.format(
                nu=_tijd(self._nummer / self._bron.fps),
                totaal=_tijd(self._bron.aantal / self._bron.fps),
                frame=self._nummer + 1,
                frames=self._bron.aantal,
            )
        )

    def _keuze(self) -> Blurkeuze:
        """De blurkeuze uit het zijpaneel, aangevuld met de maskers van de getoonde camera."""
        keuze = self._zijpaneel.keuze()
        if not self._sessie:
            return keuze
        # Kopieën: de export loopt op een andere thread terwijl de gebruiker verder kan bewerken
        return replace(
            keuze, maskers=list(self._sessie.maskers), wissels=dict(self._sessie.wissels)
        )

    # --- handmatige maskers ---------------------------------------------------------------

    def _maskers_in_beeld(self) -> list[Maskerweergave]:
        if not self._sessie:
            return []
        return [
            (m.vorm, m.punten_op(self._nummer), m.blurren, i == self._sessie.masker)
            for i, m in enumerate(self._sessie.maskers)
            if m.actief(self._nummer)
        ]

    def _toon_maskers(self) -> None:
        """Ververst de maskerlijst in het zijpaneel en het beeld."""
        if not self._sessie or not self._bron:
            return
        fps = self._bron.fps
        regels = [
            (
                m.naam,
                teksten.MASKER_INFO.format(
                    vorm=m.vorm.value, van=_tijd(m.van / fps), tot=_tijd(m.tot / fps)
                ),
                m.blurren,
            )
            for i, m in enumerate(self._sessie.maskers)
        ]
        self._zijpaneel.vul_maskers(regels, self._sessie.masker)
        self._zet_status()
        self._teken()
        self._leg_vast()

    def _wijzig_masker(self, wijziging: Callable[[Masker], Masker]) -> None:
        """Past het gekozen masker aan en ververst."""
        if self._sessie and self._sessie.masker is not None:
            i = self._sessie.masker
            self._sessie.maskers[i] = wijziging(self._sessie.maskers[i])
            self._toon_maskers()

    def _persoon_wissel(self, persoon_id: int) -> None:
        """Zet de blur van een persoon vanaf het huidige frame om (of maakt dat ongedaan)."""
        if self._sessie:
            huidig = self._sessie.wissels.get(persoon_id, frozenset())
            self._sessie.wissels[persoon_id] = huidig ^ {self._nummer}
            self._teken()
            self._leg_vast()

    def _masker_nieuw(self, vorm: Vorm) -> None:
        self._tekendoel = None
        self._begin_tekenen(vorm)

    def _masker_sleutel(self) -> None:
        if self._sessie and self._sessie.masker is not None:
            self._tekendoel = self._sessie.masker
            self._begin_tekenen(self._sessie.maskers[self._tekendoel].vorm)

    def _begin_tekenen(self, vorm: Vorm) -> None:
        self._pauzeer()
        self._weergave.start_tekenen(vorm)
        self.statusBar().showMessage(
            teksten.TEKEN_KLIKKEN if vorm is Vorm.VEELHOEK else teksten.TEKEN_SLEPEN
        )

    def _getekend(self, vorm: Vorm, punten: tuple[Punt, ...]) -> None:
        """Een voltooide tekening wordt een nieuw masker of een sleutelframe van het gekozen."""
        if not self._sessie or not self._bron:
            return
        if self._tekendoel is None:
            self._sessie.maskers.append(
                Masker(vorm, {self._nummer: punten}, self._nummer, self._bron.aantal - 1)
            )
            self._sessie.masker = len(self._sessie.maskers) - 1
            self._toon_maskers()
        else:
            self._wijzig_masker(lambda m: m.met_sleutel(self._nummer, punten))
        self.statusBar().clearMessage()

    def _masker_volg(self) -> None:
        """Volgt het gekozen masker automatisch vanaf het huidige frame (op een aparte thread)."""
        if not self._sessie or self._sessie.masker is None or not self._bron:
            return
        sessie, index, begin = self._sessie, self._sessie.masker, self._nummer
        masker = sessie.maskers[index]

        def klaar(nieuw: Masker) -> None:
            sessie.maskers[index] = nieuw
            self._toon_maskers()

        self._taak(
            lambda voortgang: volg_masker(sessie.bron, masker, begin, voortgang),
            teksten.VOORTGANG_VOLGEN,
            klaar,
        )

    def _masker_bereik(self, *, van: bool) -> None:
        """Laat het gekozen masker op dit frame beginnen (van) of eindigen."""
        nu = self._nummer
        if van:
            self._wijzig_masker(lambda m: replace(m, van=nu, tot=max(m.tot, nu)))
        else:
            self._wijzig_masker(lambda m: replace(m, tot=nu, van=min(m.van, nu)))

    def _masker_naam(self, rij: int, naam: str) -> None:
        # Alleen de naam wijzigt: de lijst niet opnieuw opbouwen, anders verliest het veld de focus
        if self._sessie and rij < len(self._sessie.maskers):
            self._sessie.maskers[rij] = replace(self._sessie.maskers[rij], naam=naam)
            self._leg_vast()

    def _masker_blurren(self, blurren: bool) -> None:
        self._wijzig_masker(lambda m: replace(m, blurren=blurren))

    def _masker_kiezen(self, rij: int) -> None:
        if self._sessie:
            self._sessie.masker = rij if rij >= 0 else None
            self._teken()

    def _masker_verwijder(self) -> None:
        if self._sessie and self._sessie.masker is not None:
            del self._sessie.maskers[self._sessie.masker]
            self._sessie.masker = len(self._sessie.maskers) - 1 if self._sessie.maskers else None
            self._toon_maskers()

    def _kies_personen(self, x1: float, y1: float, x2: float, y2: float, toevoegen: bool) -> None:
        """Kiest de persoon op een klik, of alle personen die een opgetrokken kader raken."""
        if not self._analyse:
            return
        links, rechts, boven, onder = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
        if rechts - links < MIN_KADER and onder - boven < MIN_KADER:
            gevonden = self._analyse.id_op(self._nummer, x1, y1)
            ids = set() if gevonden is None else {gevonden}
        else:
            ids = {
                i
                for i, p in self._analyse.per_frame.get(self._nummer, {}).items()
                if p.box.x1 <= rechts
                and p.box.x2 >= links
                and p.box.y1 <= onder
                and p.box.y2 >= boven
            }
        self._zijpaneel.selecteer(ids, wissel=toevoegen)

    # --- analyse en export op een aparte thread -----------------------------------------

    def _analyseer(self) -> None:
        if self._pad is None:
            return
        pad, interval, kwaliteit = self._pad, self._zijpaneel.interval, self._zijpaneel.kwaliteit
        soorten = self._zijpaneel.soorten
        stuk = self._sessie.stuk if self._sessie else None
        self._taak(
            lambda voortgang: analyseer(
                pad,
                gedeelde_detector(kwaliteit),
                interval,
                voortgang,
                extra_detectors(soorten),
                soorten,
                stuk,
            ),
            teksten.VOORTGANG_ANALYSE,
            lambda analyse: self._analyse_klaar(analyse, stuk),
        )

    def _zet_stuk(self, *, begin: bool) -> None:
        """Laat de analyse op dit frame beginnen of eindigen."""
        if not self._sessie or not self._bron:
            return
        eerste, laatste = self._sessie.stuk or (0, self._laatste_frame)
        if begin:
            eerste, laatste = self._nummer, max(laatste, self._nummer)
        else:
            eerste, laatste = min(eerste, self._nummer), self._nummer
        self._sessie.stuk = (eerste, laatste)
        self._zet_stuk_tekst(self._sessie.stuk)

    def _zet_stuk_tekst(self, stuk: tuple[int, int]) -> None:
        if self._bron:
            fps = self._bron.fps
            self._zijpaneel.zet_stuk(
                teksten.STUK_TEKST.format(van=_tijd(stuk[0] / fps), tot=_tijd(stuk[1] / fps))
            )

    def _wis_stuk(self) -> None:
        if self._sessie:
            self._sessie.stuk = None
            self._zijpaneel.zet_stuk(teksten.STUK_GEEN)

    def _analyse_klaar(self, analyse: Analyse, stuk: tuple[int, int] | None = None) -> None:
        assert self._sessie is not None
        if stuk:
            # Een stuk vervangt alleen dat stuk; keuzes en namen van de rest blijven
            analyse = voeg_samen(self._sessie.analyse, analyse, stuk)
            self._sessie.analyse = analyse
        else:
            self._sessie.analyse, self._sessie.afwijkend = analyse, {}
            self._sessie.wissels, self._sessie.namen = {}, {}
        if self._namen:
            nummer = self._sessies.index(self._sessie)
            self._zijpaneel.markeer_camera(nummer, self._namen[nummer], True)
        self._zijpaneel.vul(
            analyse.bereiken(), self._sessie.bron.fps, self._sessie.afwijkend, self._sessie.namen
        )
        self._leg_vast()
        self._prestatie = teksten.PRESTATIE.format(apparaat=analyse.apparaat, fps=self._snelheid)
        self._meting.setText(self._prestatie)
        self.statusBar().showMessage(
            teksten.KLAAR_ANALYSE.format(aantal=len(analyse.bereiken())), 10000
        )

    def _exporteer(self) -> None:
        if self._sessie is None or not self._sessie.bewerkt:
            return
        if not self._controle_akkoord():
            return
        if self._sessie.pad.is_dir():
            self._exporteer_sense()
            return
        pad, analyse = self._sessie.pad, self._sessie.analyse or LEGE_ANALYSE
        standaard = pad.with_name(pad.stem + teksten.EXPORT_SUFFIX + ".mp4")
        doel, _ = QFileDialog.getSaveFileName(
            self, teksten.KIES_EXPORT, str(standaard), teksten.FILTER_EXPORT
        )
        if not doel:
            return
        keuze = self._keuze()
        rapport = self._rapport(self._sessie, pad.name, Path(doel).name, keuze)
        self._taak(
            lambda voortgang: exporteer(pad, Path(doel), analyse, keuze, voortgang),
            teksten.VOORTGANG_EXPORT,
            lambda encoder: self._klaar_export(doel, encoder, rapport),
        )

    def _exporteer_sense(self) -> None:
        """Alle geanalyseerde camera's in één keer naar een nieuwe export."""
        assert self._sessie
        keuze = self._zijpaneel.keuze()
        self._sessie.afwijkend = self._zijpaneel.afwijkend()
        # Standaard en omkeren gelden voor alle camera's; uitzonderingen per persoon per camera
        taken = [
            SenseTaak(
                s.pad,
                s.analyse or LEGE_ANALYSE,
                replace(
                    keuze,
                    afwijkend=dict(s.afwijkend),
                    maskers=list(s.maskers),
                    wissels=dict(s.wissels),
                ),
            )
            for s in self._sessies
            if s.bewerkt
        ]
        zonder = [naam for s, naam in zip(self._sessies, self._namen, strict=True) if not s.bewerkt]
        if zonder and (
            QMessageBox.question(
                self,
                teksten.KIES_EXPORT,
                teksten.VRAAG_ONGEANALYSEERD.format(namen="\n".join(zonder)),
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        wortel = export_wortel(self._sessie.pad)
        gekozen = QFileDialog.getExistingDirectory(
            self, teksten.KIES_EXPORT_MAP, str(wortel.parent)
        )
        if not gekozen:
            return
        doel = Path(gekozen) / (wortel.name + teksten.EXPORT_SENSE_SUFFIX)
        rapport = "\n".join(
            self._rapport(s, s.titel, doel.name, replace(keuze, afwijkend=dict(s.afwijkend)))
            for s in self._sessies
            if s.bewerkt
        )
        self._taak(
            lambda voortgang: exporteer_sense(taken, doel, voortgang),
            teksten.VOORTGANG_EXPORT,
            lambda encoder: self._klaar_export(str(doel), encoder, rapport),
        )

    def _batch(self) -> None:
        """Meerdere video's na elkaar analyseren en exporteren met de huidige instellingen."""
        paden, _ = QFileDialog.getOpenFileNames(
            self,
            teksten.KIES_BATCH,
            str(self._pad.parent if self._pad else ""),
            teksten.FILTER_VIDEO,
        )
        te_doen = [Path(p) for p in paden if not uitvoerpad(Path(p)).exists()]
        if paden and not te_doen:
            QMessageBox.information(self, teksten.FOUT_TITEL, teksten.BATCH_NIETS)
            return
        if not te_doen or (
            QMessageBox.question(
                self, teksten.MENU_BATCH, teksten.VRAAG_BATCH.format(aantal=len(te_doen))
            )
            != QMessageBox.StandardButton.Yes
        ):
            return
        keuze, kwaliteit = self._zijpaneel.keuze(), self._zijpaneel.kwaliteit
        soorten = self._zijpaneel.soorten
        self._taak(
            lambda voortgang: verwerk(
                te_doen,
                gedeelde_detector(kwaliteit),
                extra_detectors(soorten),
                soorten,
                keuze,
                voortgang,
            ),
            teksten.VOORTGANG_BATCH,
            lambda klaar: self.statusBar().showMessage(
                teksten.KLAAR_BATCH.format(aantal=len(klaar)), 15000
            ),
        )

    def _rapport(self, sessie: Sessie, bron: str, uitvoer: str, keuze: Blurkeuze) -> str:
        """Tekst van het rapport bij een export, opgesteld vóór de export (toestand van nu)."""
        return maak_rapport(
            bron,
            uitvoer,
            datetime.now(),
            sessie.analyse or LEGE_ANALYSE,
            replace(keuze, wissels=dict(sessie.wissels)),
            sessie.namen if sessie is not self._sessie else self._zijpaneel.namen(),
            sessie.maskers,
            sessie.bron.fps,
        )

    def _controle_akkoord(self) -> bool:
        """Waarschuwt voor korte of onzekere sporen; False als de gebruiker eerst wil nakijken."""
        if not self._analyse or not self._bron:
            return True
        twijfels = controleer(self._analyse, self._bron.fps)
        if not twijfels:
            return True
        fps = self._bron.fps
        lijst = "\n".join(
            teksten.CONTROLE_REGEL.format(
                naam=self._zijpaneel.naam_van(t.persoon_id),
                tijd=_tijd(t.frame / fps),
                reden=teksten.CONTROLE_REDEN[t.reden.value],
            )
            for t in twijfels[:8]
        )
        vraag = QMessageBox(self)
        vraag.setWindowTitle(teksten.CONTROLE_TITEL)
        vraag.setText(teksten.CONTROLE_VRAAG.format(lijst=lijst))
        toch = vraag.addButton(teksten.CONTROLE_TOCH, QMessageBox.ButtonRole.AcceptRole)
        nakijken = vraag.addButton(teksten.CONTROLE_NAKIJKEN, QMessageBox.ButtonRole.RejectRole)
        vraag.setDefaultButton(nakijken)
        vraag.exec()
        if vraag.clickedButton() is toch:
            return True
        self._zoek(twijfels[0].frame)
        return False

    def _klaar_export(self, doel: str, encoder: str, rapport: str) -> None:
        # Het rapport komt naast de uitvoer (bij een map: ernaast, met de naam van de map)
        pad = Path(doel)
        pad = pad.with_name(pad.name + "_rapport.txt") if pad.is_dir() else pad.with_suffix(".txt")
        pad.write_text(rapport, encoding="utf-8")
        self.statusBar().showMessage(
            teksten.KLAAR_EXPORT.format(pad=doel, encoder=encoder, fps=self._snelheid), 15000
        )

    def _taak(
        self,
        taak: Callable[[Voortgang], object],
        melding: str,
        klaar: Callable[..., None],
    ) -> None:
        """Start een zware taak; annuleren geeft None terug en wordt netjes afgehandeld."""
        self._pauzeer()
        self._start = perf_counter()
        self._voortgang.setRange(0, 0)
        self._voortgang.setFormat(teksten.MODEL_LADEN)
        self._annuleer.setEnabled(True)
        werker = Werker(taak)
        werker.voortgang.connect(lambda g, t: self._meld(melding, g, t))
        werker.klaar.connect(lambda uitkomst: klaar(uitkomst) if uitkomst else self._geannuleerd())
        werker.mislukt.connect(lambda fout: QMessageBox.critical(self, teksten.FOUT_TITEL, fout))
        werker.finished.connect(self._werker_klaar)
        self._werker = werker
        self._zet_status()
        werker.start()

    def _meld(self, melding: str, gedaan: int, totaal: int) -> None:
        if self._voortgang.maximum() == 0:
            # Eerste melding: het model is geladen. De snelheid telt vanaf nu, niet de laadtijd.
            self._start = perf_counter()
        elapsed = perf_counter() - self._start
        self._snelheid = gedaan / elapsed if elapsed > 0 else 0.0
        self._voortgang.setRange(0, totaal)
        self._voortgang.setValue(gedaan)
        self.statusBar().showMessage(
            melding.format(gedaan=gedaan, totaal=totaal, fps=self._snelheid)
        )

    def laad_apparaten(self) -> None:
        """Haalt de rekenapparaten op een achtergrondthread op (dat laadt de GPU-driver)."""
        self._apparaten_taak = Werker(lambda _: rekenapparaten())
        self._apparaten_taak.klaar.connect(
            lambda apparaten: self._zijpaneel.zet_apparaten(apparaten, apparaat_keuze())
        )
        self._apparaten_taak.start()

    def _apparaat_gekozen(self, keuze: str | None) -> None:
        """Zet het rekenapparaat vast (of terug op automatisch) en laadt de modellen opnieuw."""
        kies_apparaat(keuze)
        voorlaad()
        self.statusBar().showMessage(teksten.APPARAAT_GEKOZEN, 8000)

    def _stop_taak(self) -> None:
        """Vraagt de lopende taak te stoppen; die doet dat bij het volgende frame."""
        if self._werker:
            self._werker.requestInterruption()
            self._annuleer.setEnabled(False)
            self.statusBar().showMessage(teksten.STOPPEN)

    def _geannuleerd(self) -> None:
        self.statusBar().showMessage(teksten.GEANNULEERD, 5000)

    def _werker_klaar(self) -> None:
        self._werker = None
        self._zet_status()

    def _zet_status(self) -> None:
        bezig = self._werker is not None
        self._zijpaneel.zet_status(
            video_open=self._bron is not None,
            bezig=bezig,
            analyse_klaar=bool(self._sessie and self._sessie.bewerkt),
        )
        # Een andere video openen tijdens een taak zou de uitkomst aan de verkeerde video koppelen
        self._actie_openen.setEnabled(not bezig)
        self._voortgang.setVisible(bezig)
        self._annuleer.setVisible(bezig)

    def closeEvent(self, event: QCloseEvent) -> None:
        # Een lopende taak eerst netjes stoppen, anders blijft de thread achter
        if self._werker:
            self._werker.requestInterruption()
            self._werker.wait()
        self._stop_stroom()
        super().closeEvent(event)
