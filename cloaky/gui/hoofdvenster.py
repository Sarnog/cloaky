"""Hoofdvenster: video met voorvertoning, zijpaneel met personen, afspeelbalk en statusbalk."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field, replace
from pathlib import Path
from time import perf_counter

import av
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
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
from cloaky.gui.videoweergave import Videoweergave
from cloaky.gui.werker import Werker
from cloaky.gui.zijpaneel import Zijpaneel
from cloaky.kern.analyse import Analyse, Voortgang, analyseer
from cloaky.kern.blur import Modus, blur_frame
from cloaky.kern.bron import Beeld, Bron
from cloaky.kern.detector import gedeelde_detector
from cloaky.kern.export import SenseTaak, exporteer, exporteer_sense
from cloaky.kern.sense import export_wortel, open_bron, vind_cameras


def _tijd(seconden: float) -> str:
    return f"{int(seconden) // 60}:{int(seconden) % 60:02d}"


# Wachttijd (ms) na de laatste beweging van de voortgangsbalk voor er gezocht wordt
ZOEK_VERTRAGING_MS = 40


@dataclass
class Sessie:
    """Eén geopende video of camera, met zijn eigen analyse en keuze van personen."""

    pad: Path
    bron: Bron
    titel: str
    analyse: Analyse | None = None
    # Per persoon-id de eigen blurmodus, voor wie niet de standaard volgt
    afwijkend: dict[int, Modus] = field(default_factory=dict)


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
        self._nummer = 0
        self._beeld: Beeld | None = None
        self._werker: Werker | None = None
        self._start = 0.0
        # Laatst gemeten verwerkingssnelheid van de lopende of laatste taak (frames per seconde)
        self._snelheid = 0.0
        self._prestatie = teksten.GEEN_PRESTATIE
        self._namen: list[str] = []

        self._weergave = Videoweergave()
        self._zijpaneel = Zijpaneel()
        self._speel = QPushButton(teksten.SPEEL)
        self._speel.setShortcut(QKeySequence(Qt.Key.Key_Space))
        self._schuif = QSlider(Qt.Orientation.Horizontal)
        self._tijd = QLabel()
        self._voortgang = QProgressBar()
        self._annuleer = QPushButton(teksten.ANNULEREN)
        self._meting = QLabel(self._prestatie)
        self._timer = QTimer(self)
        # Tijdens slepen van de balk wordt pas gezocht als de muis even stilstaat, anders
        # decodeert elke tussenstap een heel stuk video en loopt de balk achter de muis aan
        self._zoektimer = QTimer(self, singleShot=True, interval=ZOEK_VERTRAGING_MS)
        self._bouw_indeling()
        self._bouw_menu()

        self._timer.timeout.connect(self._volgend)
        self._speel.clicked.connect(self._wissel_afspelen)
        self._schuif.valueChanged.connect(self._balk_verplaatst)
        self._zoektimer.timeout.connect(lambda: self._zoek(self._schuif.value()))
        self._annuleer.clicked.connect(lambda: self._werker and self._werker.requestInterruption())
        self._weergave.geklikt.connect(self._klik)
        self._zijpaneel.gewijzigd.connect(self._teken)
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
        balk.addWidget(self._speel)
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
        status.addWidget(self._voortgang, stretch=1)
        status.addWidget(self._annuleer)
        status.addPermanentWidget(self._meting)

    def _bouw_menu(self) -> None:
        bestand = self.menuBar().addMenu(teksten.MENU_BESTAND)
        self._actie_openen = bestand.addAction(
            teksten.MENU_OPENEN, QKeySequence.StandardKey.Open, self._open
        )
        bestand.addAction(teksten.MENU_OPENEN_SENSE, self._open_sense)
        bestand.addAction(teksten.MENU_EXPORTEREN, QKeySequence("Ctrl+E"), self._exporteer)
        bestand.addSeparator()
        bestand.addAction(teksten.MENU_AFSLUITEN, self.close)
        help_menu = self.menuBar().addMenu(teksten.MENU_HELP)
        help_menu.addAction(teksten.MENU_OVER, lambda: over_venster(self, self._prestatie).exec())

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
        map = QFileDialog.getExistingDirectory(self, teksten.KIES_SENSE)
        if not map:
            return
        cameras = vind_cameras(Path(map))
        if not cameras:
            QMessageBox.critical(self, teksten.FOUT_TITEL, teksten.FOUT_GEEN_SENSE)
            return
        self._laad(
            [(c.map, f"{export_wortel(c.map).name} · {c.naam}") for c in cameras],
            [c.naam for c in cameras],
        )

    def _laad(self, bronnen: list[tuple[Path, str]], namen: list[str] | None = None) -> None:
        """Opent één of meer bronnen (pad, titel); de eerste wordt getoond."""
        try:
            sessies = [Sessie(pad, open_bron(pad), titel) for pad, titel in bronnen]
        except (av.error.FFmpegError, IndexError, ValueError, OSError) as fout:
            QMessageBox.critical(self, teksten.FOUT_TITEL, teksten.FOUT_OPENEN.format(reden=fout))
            return
        for oud in self._sessies:
            oud.bron.sluit()
        self._sessies, self._sessie = sessies, None
        self._namen = namen or []
        self._zijpaneel.zet_cameras(self._namen)
        self._activeer(0)

    def _activeer(self, nummer: int) -> None:
        """Toont een andere camera; keuze en analyse van de vorige blijven bewaard."""
        if self._sessie and self._sessie.analyse:
            self._sessie.afwijkend = self._zijpaneel.afwijkend()
        self._sessie = sessie = self._sessies[nummer]
        self._zijpaneel.kies_camera(nummer)
        self.setWindowTitle(f"{sessie.titel} - {teksten.VENSTERTITEL}")
        self._zijpaneel.leeg()
        if sessie.analyse:
            self._zijpaneel.vul(sessie.analyse.bereiken(), sessie.bron.fps, sessie.afwijkend)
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
        self._stroom = self._bron.frames(nummer)
        self._volgend()

    def _volgend(self) -> None:
        volgend = next(self._stroom, None) if self._stroom else None
        if volgend is None:
            self._pauzeer()
            return
        self._nummer, self._beeld = volgend
        self._schuif.blockSignals(True)
        self._schuif.setValue(self._nummer)
        self._schuif.blockSignals(False)
        self._teken()

    def _wissel_afspelen(self) -> None:
        if self._bron is None:
            return
        if self._timer.isActive():
            self._pauzeer()
        else:
            self._timer.start(round(1000 / self._bron.fps))
            self._speel.setText(teksten.PAUZE)

    def _pauzeer(self) -> None:
        self._timer.stop()
        self._speel.setText(teksten.SPEEL)

    def _teken(self) -> None:
        """Toont het huidige frame met kaders en (optioneel) de blur van aangevinkte personen."""
        if self._beeld is None or self._bron is None:
            self._weergave.leeg()
            return
        personen = self._analyse.per_frame.get(self._nummer, {}) if self._analyse else {}
        keuze = self._zijpaneel.keuze()
        beeld = (
            blur_frame(self._beeld, personen, keuze)
            if self._zijpaneel.voorvertoning
            else self._beeld
        )
        # Een kader is rood als die persoon geblurd wordt
        kaders = (
            [(p.box, keuze.modus(i) is not Modus.GEEN) for i, p in personen.items()]
            if self._zijpaneel.kaders
            else []
        )
        self._weergave.toon(beeld, kaders)
        self._tijd.setText(
            teksten.TIJD.format(
                nu=_tijd(self._nummer / self._bron.fps),
                totaal=_tijd(self._bron.aantal / self._bron.fps),
            )
        )

    def _klik(self, x: float, y: float) -> None:
        if self._analyse and (persoon := self._analyse.id_op(self._nummer, x, y)) is not None:
            self._zijpaneel.wissel(persoon)

    # --- analyse en export op een aparte thread -----------------------------------------

    def _analyseer(self) -> None:
        if self._pad is None:
            return
        pad, interval, kwaliteit = self._pad, self._zijpaneel.interval, self._zijpaneel.kwaliteit
        self._taak(
            lambda voortgang: analyseer(pad, gedeelde_detector(kwaliteit), interval, voortgang),
            teksten.VOORTGANG_ANALYSE,
            self._analyse_klaar,
        )

    def _analyse_klaar(self, analyse: Analyse) -> None:
        assert self._sessie is not None
        self._sessie.analyse, self._sessie.afwijkend = analyse, {}
        if self._namen:
            nummer = self._sessies.index(self._sessie)
            self._zijpaneel.markeer_camera(nummer, self._namen[nummer], True)
        self._zijpaneel.vul(analyse.bereiken(), self._sessie.bron.fps)
        self._prestatie = teksten.PRESTATIE.format(apparaat=analyse.apparaat, fps=self._snelheid)
        self._meting.setText(self._prestatie)
        self.statusBar().showMessage(
            teksten.KLAAR_ANALYSE.format(aantal=len(analyse.bereiken())), 10000
        )

    def _exporteer(self) -> None:
        if self._sessie is None or self._sessie.analyse is None:
            return
        if self._sessie.pad.is_dir():
            self._exporteer_sense()
            return
        pad, analyse = self._sessie.pad, self._sessie.analyse
        standaard = pad.with_name(pad.stem + teksten.EXPORT_SUFFIX + ".mp4")
        doel, _ = QFileDialog.getSaveFileName(
            self, teksten.KIES_EXPORT, str(standaard), teksten.FILTER_EXPORT
        )
        if not doel:
            return
        keuze = self._zijpaneel.keuze()
        self._taak(
            lambda voortgang: exporteer(pad, Path(doel), analyse, keuze, voortgang),
            teksten.VOORTGANG_EXPORT,
            lambda encoder: self._klaar_export(doel, encoder),
        )

    def _exporteer_sense(self) -> None:
        """Alle geanalyseerde camera's in één keer naar een nieuwe export."""
        assert self._sessie
        keuze = self._zijpaneel.keuze()
        self._sessie.afwijkend = self._zijpaneel.afwijkend()
        # Standaard en omkeren gelden voor alle camera's; uitzonderingen per persoon per camera
        taken = [
            SenseTaak(s.pad, s.analyse, replace(keuze, afwijkend=s.afwijkend))
            for s in self._sessies
            if s.analyse
        ]
        zonder = [naam for s, naam in zip(self._sessies, self._namen, strict=True) if not s.analyse]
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
        map = QFileDialog.getExistingDirectory(self, teksten.KIES_EXPORT_MAP, str(wortel.parent))
        if not map:
            return
        doel = Path(map) / (wortel.name + teksten.EXPORT_SENSE_SUFFIX)
        self._taak(
            lambda voortgang: exporteer_sense(taken, doel, voortgang),
            teksten.VOORTGANG_EXPORT,
            lambda encoder: self._klaar_export(str(doel), encoder),
        )

    def _klaar_export(self, doel: str, encoder: str) -> None:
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

    def _geannuleerd(self) -> None:
        self.statusBar().showMessage(teksten.GEANNULEERD, 5000)

    def _werker_klaar(self) -> None:
        self._werker = None
        self._zet_status()

    def _zet_status(self) -> None:
        bezig = self._werker is not None
        self._zijpaneel.zet_status(
            video_open=self._bron is not None, bezig=bezig, analyse_klaar=self._analyse is not None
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
        super().closeEvent(event)
