"""Hoofdvenster: video met voorvertoning, zijpaneel met personen, afspeelbalk en statusbalk."""

from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import partial
from pathlib import Path

import av
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QMainWindow,
    QMenu,
    QMessageBox,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from cloaky import teksten
from cloaky.gui.afspeelbalk import Afspeelbalk
from cloaky.gui.help import help_venster
from cloaky.gui.over import over_venster
from cloaky.gui.taalmenu import voeg_taalmenu_toe
from cloaky.gui.taken import Taken
from cloaky.gui.thema import voeg_themamenu_toe
from cloaky.gui.tijd import tijd
from cloaky.gui.tijdlijn import Baan, Tijdlijn
from cloaky.gui.videoweergave import Kader, Maskerweergave, Videoweergave
from cloaky.gui.werker import Werker
from cloaky.gui.zijpaneel import Zijpaneel
from cloaky.kern.analyse import Analyse, Voortgang, analyseer, voeg_samen
from cloaky.kern.batch import uitvoerpad, verwerk
from cloaky.kern.blur import Blurkeuze, Modus, blur_frame
from cloaky.kern.bron import Bron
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
from cloaky.kern.geheugen import herstel, onthoud
from cloaky.kern.masker import Masker, Punt, Vorm
from cloaky.kern.maskervolgen import volg_masker
from cloaky.kern.objectvolger import volgapparaat
from cloaky.kern.project import EXTENSIE, Project, Werk, bewaar, laad
from cloaky.kern.rapport import maak_rapport
from cloaky.kern.sense import export_wortel, open_bron, vind_cameras
from cloaky.kern.tijdlijn import segmenten
from cloaky.kern.typen import Soort, standaardnaam

# Voor een export met alleen handmatige maskers: geen automatisch gevonden personen
LEGE_ANALYSE = Analyse({}, "-")
# Een muisbeweging kleiner dan dit (in beeldpixels) telt als klik, niet als kader om personen
MIN_KADER = 4.0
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
        # Achtergrondthread die de rekenapparaten ophaalt (zie laad_apparaten)
        self._apparaten_taak: Werker | None = None
        self._namen: list[str] = []
        # Index van het masker waarvan een sleutelframe getekend wordt (None: een nieuw masker)
        self._tekendoel: int | None = None
        # Of het getekende masker meteen automatisch gevolgd wordt (Object selecteren en volgen)
        self._volg_na_tekenen = False

        self._weergave = Videoweergave()
        self._zijpaneel = Zijpaneel()
        self._balk = Afspeelbalk()
        self._tijdlijn = Tijdlijn()
        self._taken = Taken(self)
        self._bouw_indeling()
        self._bouw_menu()

        self._balk.frame_getoond.connect(self._teken)
        self._balk.frame_getoond.connect(lambda: self._tijdlijn.zet_frame(self._balk.nummer))
        self._tijdlijn.gezocht.connect(self._balk.sleep_naar)
        self._tijdlijn.gekozen.connect(lambda i: self._zijpaneel.selecteer({i}))
        self._zijpaneel.selectie_gewijzigd.connect(
            lambda: self._tijdlijn.zet_selectie(self._zijpaneel.geselecteerd())
        )
        self._zijpaneel.gewijzigd.connect(self._hernoem_tijdlijn)
        self._taken.veranderd.connect(self._taken_veranderd)
        self._weergave.gekozen.connect(self._kies_personen)
        self._weergave.dubbelgeklikt.connect(self._zijpaneel.wissel_selectie)
        # Een naam is te wijzigen in de lijst, op de tijdlijn en op het label in het beeld
        self._weergave.kader_hernoemen.connect(self._hernoem_persoon)
        self._tijdlijn.hernoemen.connect(self._hernoem_persoon)
        self._weergave.masker_hernoemen.connect(self._hernoem_masker)
        self._weergave.kader_menu.connect(self._kader_menu)
        self._weergave.masker_menu.connect(self._masker_menu)
        self._weergave.getekend.connect(self._getekend)
        # Verplaatsen is een nieuw sleutelframe op dit frame, net als opnieuw tekenen
        self._weergave.verplaatst.connect(
            lambda punten: self._wijzig_masker(lambda m: m.met_sleutel(self._balk.nummer, punten))
        )
        paneel = self._zijpaneel
        paneel.masker_nieuw.connect(self._masker_nieuw)
        paneel.object_volgen.connect(partial(self._masker_nieuw, Vorm.RECHTHOEK, volgen=True))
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
        self._zijpaneel.spring_naar.connect(self._balk.zoek)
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
        links = QVBoxLayout()
        links.addWidget(self._weergave, stretch=1)
        links.addWidget(self._balk)
        links.addWidget(self._tijdlijn)
        centraal = QHBoxLayout()
        centraal.addLayout(links, stretch=1)
        # Past het paneel niet in een laag venster, dan scrolt het: nooit onderdelen over elkaar
        schuif = QScrollArea()
        schuif.setWidget(self._zijpaneel)
        schuif.setWidgetResizable(True)
        schuif.setFrameShape(QFrame.Shape.NoFrame)
        schuif.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        schuif.setFixedWidth(
            self._zijpaneel.width() + schuif.verticalScrollBar().sizeHint().width()
        )
        centraal.addWidget(schuif)
        hoofd = QWidget()
        hoofd.setLayout(centraal)
        self.setCentralWidget(hoofd)
        status = self.statusBar()
        # Ruimte rondom de onderbalk en geen sleepvakje in de hoek: alles blijft binnen de marge
        status.setSizeGripEnabled(False)
        status.setContentsMargins(*STATUS_MARGE)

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
        beeld.addSeparator()
        voeg_themamenu_toe(beeld)
        voeg_taalmenu_toe(beeld, self)
        self._bouw_afspeelmenu()
        help_menu = self.menuBar().addMenu(teksten.MENU_HELP)
        help_menu.addAction(
            teksten.MENU_SNELTOETSEN, QKeySequence.StandardKey.HelpContents, self._toon_help
        )
        help_menu.addAction(
            teksten.MENU_OVER, lambda: over_venster(self, self._taken.prestatie).exec()
        )

    def _toon_help(self) -> None:
        help_venster(self).exec()

    def _bouw_afspeelmenu(self) -> None:
        menu = self.menuBar().addMenu(teksten.MENU_AFSPELEN)
        self._balk.vul_menu(menu)
        menu.addAction(
            teksten.MENU_VORIGE, QKeySequence("Ctrl+Left"), lambda: self._spring_gebeurtenis(-1)
        )
        menu.addAction(
            teksten.MENU_VOLGENDE, QKeySequence("Ctrl+Right"), lambda: self._spring_gebeurtenis(1)
        )
        menu.addSeparator()
        self._balk.vul_menu_tijd(menu)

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
        self._balk.stop()
        self._onthoud_alles()
        for oud in self._sessies:
            oud.bron.sluit()
        # Zonder project: pak op wat Cloaky eerder van deze video onthouden heeft
        hersteld = werken is None
        kandidaten: list[Werk | None] = (
            list(werken) if werken else [herstel(sessie.pad) for sessie in sessies]
        )
        for sessie, werk in zip(sessies, kandidaten, strict=False):
            if werk:
                sessie.analyse, sessie.afwijkend, sessie.maskers = (
                    werk.analyse,
                    werk.afwijkend,
                    werk.maskers,
                )
                sessie.wissels, sessie.namen = werk.wissels, werk.namen
        if hersteld and any(w and w.analyse for w in kandidaten):
            self.statusBar().showMessage(teksten.HERSTELD, 8000)
        self._sessies, self._sessie = sessies, None
        self._namen = namen or []
        self._zijpaneel.zet_cameras(self._namen)
        for nummer, sessie in enumerate(sessies):
            if sessie.analyse and self._namen:
                self._zijpaneel.markeer_camera(nummer, self._namen[nummer], True)
        self._activeer(0)

    def _onthoud_alles(self) -> None:
        """Bewaart het werk aan alle geopende video's, voor de volgende keer dat ze open gaan."""
        self._onthoud_keuze()
        for s in self._sessies:
            onthoud(Werk(s.pad, s.titel, s.analyse, s.afwijkend, s.maskers, s.wissels, s.namen))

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
        self._zet_tijdlijn(sessie)
        self._weergave.herstel_zoom()
        self._wis_stuk() if sessie.stuk is None else self._zet_stuk_tekst(sessie.stuk)
        self._toon_maskers()
        self._balk.zet_bron(sessie.bron)
        self._zet_status()

    def _spring_gebeurtenis(self, richting: int) -> None:
        """Naar het volgende of vorige moment waarop iemand of iets begint of eindigt."""
        if not self._sessie:
            return
        frames = gebeurtenissen(self._analyse, self._sessie.maskers)
        doel = (volgende if richting > 0 else vorige)(frames, self._balk.nummer)
        if doel is not None:
            self._balk.zoek(doel)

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
        self._zet_tijdlijn(s)
        self._toon_maskers()

    def _zet_tijdlijn(self, sessie: Sessie) -> None:
        """Toont wie wanneer in beeld is (leeg zonder analyse)."""
        stukken = segmenten(sessie.analyse.per_frame) if sessie.analyse else {}
        self._tijdlijn.zet(
            [Baan(i, self._zijpaneel.naam_van(i), s) for i, s in sorted(stukken.items())],
            sessie.bron.aantal,
        )
        self._tijdlijn.zet_frame(self._balk.nummer)

    def _hernoem_tijdlijn(self) -> None:
        """Een naam in de lijst is veranderd: de tijdlijn toont dezelfde namen."""
        if self._analyse:
            self._tijdlijn.hernoem(
                {i: self._zijpaneel.naam_van(i) for i in self._analyse.bereiken()}
            )

    def _vraag_naam(self, huidig: str) -> str | None:
        """Vraagt een nieuwe naam (leeg = de standaardnaam); None als de gebruiker annuleert."""
        naam, akkoord = QInputDialog.getText(
            self, teksten.HERNOEM_TITEL, teksten.HERNOEM_VRAAG, text=huidig
        )
        return naam.strip() if akkoord else None

    def _hernoem_persoon(self, persoon_id: int) -> None:
        if (naam := self._vraag_naam(self._zijpaneel.naam_van(persoon_id))) is not None:
            self._zijpaneel.zet_naam(persoon_id, naam)

    def _hernoem_masker(self, rij: int) -> None:
        if not self._sessie:
            return
        huidig = self._sessie.maskers[rij].naam or teksten.MASKER_NAAM.format(nr=rij + 1)
        if (naam := self._vraag_naam(huidig)) is not None:
            self._masker_naam(rij, naam)
            self._toon_maskers()

    def _kader_menu(self, persoon_id: int, plek: QPoint) -> None:
        """Het menu op de rechter muisknop bij een persoon, voertuig of kenteken."""
        self._zijpaneel.selecteer({persoon_id})
        menu = QMenu(self)
        menu.addAction(teksten.MENU_NAAM, lambda: self._hernoem_persoon(persoon_id))
        menu.addAction(teksten.KNOP_WISSEL, lambda: self._persoon_wissel(persoon_id))
        menu.exec(plek)

    def _masker_menu(self, rij: int, plek: QPoint) -> None:
        """Het menu op de rechter muisknop bij een handmatig masker."""
        self._masker_kiezen(rij)
        menu = QMenu(self)
        menu.addAction(teksten.MENU_NAAM, lambda: self._hernoem_masker(rij))
        menu.addAction(teksten.MASKER_VOLG, self._masker_volg)
        menu.addAction(teksten.MASKER_VERWIJDER, self._masker_verwijder)
        menu.exec(plek)

    def _teken(self) -> None:
        """Toont het huidige frame met kaders en (optioneel) de blur van aangevinkte personen."""
        if self._balk.beeld is None or self._bron is None:
            self._weergave.leeg()
            return
        personen = self._analyse.per_frame.get(self._balk.nummer, {}) if self._analyse else {}
        keuze = self._keuze()
        gekozen = self._zijpaneel.geselecteerd()
        beeld = (
            blur_frame(self._balk.beeld, personen, keuze, self._balk.nummer)
            if self._zijpaneel.voorvertoning
            else self._balk.beeld
        )
        # Een kader is rood als die persoon geblurd wordt
        kaders = (
            [
                Kader(
                    i,
                    p.box,
                    keuze.modus(i, self._balk.nummer) is not Modus.GEEN,
                    self._kaderlabel(self._zijpaneel.nummer_van(i), self._zijpaneel.naam_van(i)),
                    i in gekozen,
                )
                for i, p in personen.items()
            ]
            if self._zijpaneel.kaders
            else []
        )
        self._weergave.toon(beeld, kaders, self._maskers_in_beeld())

    def _kaderlabel(self, nummer: int | str, naam: str) -> str:
        """Het label bij een kader: het nummer, met de naam erbij als die getoond mag worden."""
        if self._zijpaneel.namen_tonen and naam:
            return str(teksten.KADER_LABEL).format(nr=nummer, naam=naam)
        return str(teksten.KADER_NUMMER).format(nr=nummer)

    def _keuze(self) -> Blurkeuze:
        """De blurkeuze uit het zijpaneel, aangevuld met de maskers van de getoonde camera."""
        keuze = self._zijpaneel.keuze()
        if not self._sessie:
            return keuze
        # Kopieën: de export loopt op een andere thread terwijl de gebruiker verder kan bewerken
        return replace(
            keuze, maskers=list(self._sessie.maskers), wissels=dict(self._sessie.wissels)
        )

    def _sessiekeuze(self, sessie: Sessie) -> Blurkeuze:
        """De blurkeuze voor één camera: de algemene instellingen met zijn eigen keuzes."""
        return replace(
            self._zijpaneel.keuze(),
            afwijkend=dict(sessie.afwijkend),
            maskers=list(sessie.maskers),
            wissels=dict(sessie.wissels),
        )

    # --- handmatige maskers ---------------------------------------------------------------

    def _maskers_in_beeld(self) -> list[Maskerweergave]:
        if not self._sessie:
            return []
        return [
            Maskerweergave(
                i,
                m.vorm,
                m.punten_op(self._balk.nummer),
                m.blurren,
                i == self._sessie.masker,
                self._kaderlabel(
                    teksten.MASKER_NUMMER.format(nr=i + 1),
                    m.naam or teksten.MASKER_NAAM.format(nr=i + 1),
                ),
            )
            for i, m in enumerate(self._sessie.maskers)
            if m.actief(self._balk.nummer)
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
                    vorm=m.vorm.value, van=tijd(m.van / fps), tot=tijd(m.tot / fps)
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
            self._sessie.wissels[persoon_id] = huidig ^ {self._balk.nummer}
            self._teken()
            self._leg_vast()

    def _masker_nieuw(self, vorm: Vorm, *, volgen: bool = False) -> None:
        self._tekendoel, self._volg_na_tekenen = None, volgen
        self._begin_tekenen(vorm)

    def _masker_sleutel(self) -> None:
        if self._sessie and self._sessie.masker is not None:
            self._tekendoel = self._sessie.masker
            self._begin_tekenen(self._sessie.maskers[self._tekendoel].vorm)

    def _begin_tekenen(self, vorm: Vorm) -> None:
        self._balk.pauzeer()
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
                Masker(vorm, {self._balk.nummer: punten}, self._balk.nummer, self._bron.aantal - 1)
            )
            self._sessie.masker = len(self._sessie.maskers) - 1
            self._toon_maskers()
            if self._volg_na_tekenen:
                self._masker_volg()
        else:
            self._wijzig_masker(lambda m: m.met_sleutel(self._balk.nummer, punten))
        self.statusBar().clearMessage()

    def _masker_volg(self) -> None:
        """Volgt het gekozen masker automatisch vanaf het huidige frame (op een aparte thread)."""
        if not self._sessie or self._sessie.masker is None or not self._bron:
            return
        # Een tweede taak naast de lopende is niet te annuleren: Annuleren stopt alleen de laatste
        if self._taken.bezig:
            self.statusBar().showMessage(teksten.TAAK_BEZIG, 5000)
            return
        sessie, index, begin = self._sessie, self._sessie.masker, self._balk.nummer
        masker = sessie.maskers[index]

        def klaar(nieuw: Masker) -> None:
            sessie.maskers[index] = nieuw
            self._taken.zet_prestatie(volgapparaat())
            self._toon_maskers()

        def volg(voortgang: Voortgang) -> Masker | None:
            # Eigen bron: een videobestand is niet thread-safe en het venster leest de zijne ook
            with open_bron(sessie.pad) as eigen:
                return volg_masker(eigen, masker, begin, voortgang)

        self._taken.start(
            volg,
            teksten.VOORTGANG_VOLGEN,
            klaar,
        )

    def _masker_bereik(self, *, van: bool) -> None:
        """Laat het gekozen masker op dit frame beginnen (van) of eindigen."""
        nu = self._balk.nummer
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
            gevonden = self._analyse.id_op(self._balk.nummer, x1, y1)
            ids = set() if gevonden is None else {gevonden}
        else:
            ids = {
                i
                for i, p in self._analyse.per_frame.get(self._balk.nummer, {}).items()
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
        self._taken.start(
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
        eerste, laatste = self._sessie.stuk or (0, self._balk.laatste_frame)
        if begin:
            eerste, laatste = self._balk.nummer, max(laatste, self._balk.nummer)
        else:
            eerste, laatste = min(eerste, self._balk.nummer), self._balk.nummer
        self._sessie.stuk = (eerste, laatste)
        self._zet_stuk_tekst(self._sessie.stuk)

    def _zet_stuk_tekst(self, stuk: tuple[int, int]) -> None:
        if self._bron:
            fps = self._bron.fps
            self._zijpaneel.zet_stuk(
                teksten.STUK_TEKST.format(van=tijd(stuk[0] / fps), tot=tijd(stuk[1] / fps))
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
        self._zet_tijdlijn(self._sessie)
        self._leg_vast()
        # Meteen bewaren: een analyse kost veel tijd en mag niet verloren gaan bij een crash
        self._onthoud_alles()
        self._taken.zet_prestatie(analyse.apparaat)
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
        self._taken.start(
            lambda voortgang: exporteer(pad, Path(doel), analyse, keuze, voortgang),
            teksten.VOORTGANG_EXPORT,
            lambda encoder: self._klaar_export(doel, encoder, rapport),
        )

    def _exporteer_sense(self) -> None:
        """Alle geanalyseerde camera's in één keer naar een nieuwe export."""
        assert self._sessie
        self._onthoud_keuze()
        # Standaard en omkeren gelden voor alle camera's; uitzonderingen per persoon per camera
        taken = [
            SenseTaak(s.pad, s.analyse or LEGE_ANALYSE, self._sessiekeuze(s))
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
            self._rapport(s, s.titel, doel.name, self._sessiekeuze(s))
            for s in self._sessies
            if s.bewerkt
        )
        self._taken.start(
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
        self._taken.start(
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
        """Waarschuwt voor korte, onzekere of ongeblurde sporen in alle te exporteren camera's;
        False als de gebruiker die eerst wil nakijken."""
        self._onthoud_keuze()
        # Bij een gewone video is dit de ene sessie, bij een Sense-export elke geanalyseerde camera
        sessies = [s for s in self._sessies if s.bewerkt]
        twijfels = [
            (s, t)
            for s in sessies
            for t in controleer(s.analyse or LEGE_ANALYSE, s.bron.fps, self._sessiekeuze(s))
        ]
        if not twijfels:
            return True
        # Bij meer camera's staat de cameranaam voor elke regel
        meer = len(self._sessies) > 1
        lijst = "\n".join(
            teksten.CONTROLE_REGEL.format(
                naam=(f"{self._namen[self._sessies.index(s)]}: " if meer else "")
                + (s.namen.get(t.persoon_id) or standaardnaam(t.persoon_id)),
                tijd=tijd(t.frame / s.bron.fps),
                reden=teksten.CONTROLE_REDEN[t.reden.value],
            )
            for s, t in twijfels[:8]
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
        sessie, eerste = twijfels[0]
        if sessie is not self._sessie:
            self._activeer(self._sessies.index(sessie))
        self._balk.zoek(eerste.frame)
        return False

    def _klaar_export(self, doel: str, encoder: str, rapport: str) -> None:
        # Het rapport komt naast de uitvoer (bij een map: ernaast, met de naam van de map)
        pad = Path(doel)
        pad = pad.with_name(pad.name + "_rapport.txt") if pad.is_dir() else pad.with_suffix(".txt")
        pad.write_text(rapport, encoding="utf-8")
        self.statusBar().showMessage(
            teksten.KLAAR_EXPORT.format(pad=doel, encoder=encoder, fps=self._taken.snelheid), 15000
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

    def _taken_veranderd(self) -> None:
        """Een taak begint (dan staat het afspelen stil) of is afgelopen."""
        if self._taken.bezig:
            self._balk.pauzeer()
        self._zet_status()

    def _zet_status(self) -> None:
        bezig = self._taken.bezig
        self._zijpaneel.zet_status(
            video_open=self._bron is not None,
            bezig=bezig,
            analyse_klaar=bool(self._sessie and self._sessie.bewerkt),
        )
        # Een andere video openen tijdens een taak zou de uitkomst aan de verkeerde video koppelen
        self._actie_openen.setEnabled(not bezig)

    def closeEvent(self, event: QCloseEvent) -> None:
        # Een lopende taak eerst netjes stoppen, anders blijft de thread achter
        self._taken.wacht()
        self._balk.stop()
        self._onthoud_alles()
        super().closeEvent(event)
