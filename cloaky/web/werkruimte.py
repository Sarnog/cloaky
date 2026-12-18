"""De werkruimte van de webversie: invoer, uitvoer, de geopende video en de lopende taak."""

from datetime import datetime
from pathlib import Path

import av

from cloaky import teksten
from cloaky.kern.analyse import Voortgang, analyseer
from cloaky.kern.batch import uitvoerpad
from cloaky.kern.detector import Kwaliteit, extra_detectors, gedeelde_detector
from cloaky.kern.export import SenseTaak, exporteer, exporteer_sense
from cloaky.kern.project import Werk
from cloaky.kern.rapport import maak_rapport
from cloaky.kern.sense import export_wortel
from cloaky.web import vertaling
from cloaky.web.bestanden import VIDEO_EXTENSIES, BestandsFout, Map
from cloaky.web.taken import Bezig, Taak, Taken
from cloaky.web.video import Geopend, bewerkt

# Wat er in de uitvoermap staat: de geblurde video en zijn rapport
UITVOER_EXTENSIES = frozenset({".mp4", ".txt"})


class Werkruimte:
    """Eén gedeelde werkruimte: wie het token heeft, werkt in dezelfde video's en taken."""

    def __init__(self, data: Path) -> None:
        self.invoer = Map(data / "invoer", VIDEO_EXTENSIES, mappen=True)
        self.uitvoer = Map(data / "uitvoer", UITVOER_EXTENSIES, mappen=True)
        self.taken = Taken()
        self._geopend: Geopend | None = None

    @property
    def huidige(self) -> Geopend | None:
        return self._geopend

    @property
    def geopend(self) -> Geopend:
        """De geopende video; zonder die een fout voor de gebruiker."""
        if self._geopend is None:
            raise BestandsFout(vertaling.FOUT_GEEN_VIDEO, 404)
        return self._geopend

    def open(self, naam: str) -> Geopend:
        """Opent een video of Sense-export uit de invoermap; een eerder geopende wordt gesloten."""
        self._niet_bezig()
        pad = self.invoer.bestand(naam)
        try:
            video = Geopend(pad)
        except (av.error.FFmpegError, IndexError, ValueError, OSError) as fout:
            raise BestandsFout(vertaling.FOUT_OPENEN, 422, str(fout)) from fout
        self.sluit()
        self._geopend = video
        return video

    def sluit(self) -> None:
        if self._geopend:
            self._geopend.sluit()
            self._geopend = None

    def verwijder_invoer(self, naam: str) -> None:
        """Verwijdert een video; is die open, dan gaat hij eerst dicht."""
        self._niet_bezig()
        pad = self.invoer.bestand(naam)
        if self._geopend and self._geopend.pad == pad:
            self.sluit()
        self.invoer.verwijder(naam)

    def analyseer(self, kwaliteit: Kwaliteit) -> Taak:
        """Zoekt de personen (en gekozen soorten) in de geopende video."""
        video = self.geopend
        werk, soorten = video.werk, video.project.soorten

        def taak(voortgang: Voortgang) -> str | None:
            analyse = analyseer(
                werk.pad,
                gedeelde_detector(kwaliteit),
                None,
                voortgang,
                extra_detectors(soorten),
                soorten,
            )
            if analyse is None:
                return None
            video.zet_analyse(werk, analyse)
            return ""

        return self.taken.start("analyse", taak)

    def exporteer(self) -> Taak:
        """Schrijft de geblurde video (of complete Sense-export) met een rapport naar de uitvoer."""
        video = self.geopend
        if not video.bewerkt:
            raise BestandsFout(vertaling.FOUT_NIETS_TE_EXPORTEREN)
        if video.sense:
            return self._exporteer_sense(video)
        werk = video.werk
        uit = self.uitvoer.pad / self.uitvoernaam(werk.pad)
        analyse, keuze = video.analyse(), video.keuze()
        rapport = self._rapport(video, werk, uit.name)

        def taak(voortgang: Voortgang) -> str | None:
            if exporteer(werk.pad, uit, analyse, keuze, voortgang) is None:
                return None
            uit.with_suffix(".txt").write_text(rapport, encoding="utf-8")
            return uit.name

        return self.taken.start("export", taak)

    def _exporteer_sense(self, video: Geopend) -> Taak:
        """Alle bewerkte camera's in één nieuwe export; de rest wordt ongewijzigd meegekopieerd."""
        werken = [w for w in video.project.werken if bewerkt(w)]
        wortel = export_wortel(werken[0].pad)
        uit = self.uitvoer.pad / f"{wortel.name}{teksten.EXPORT_SENSE_SUFFIX}"
        if uit.exists():
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409)
        taken = [SenseTaak(w.pad, video.analyse(w), video.keuze(w)) for w in werken]
        rapport = "\n".join(self._rapport(video, w, uit.name) for w in werken)

        def taak(voortgang: Voortgang) -> str | None:
            if exporteer_sense(taken, uit, voortgang) is None:
                return None
            uit.with_name(uit.name + "_rapport.txt").write_text(rapport, encoding="utf-8")
            return uit.name

        return self.taken.start("export", taak)

    @staticmethod
    def _rapport(video: Geopend, werk: Werk, uitvoer: str) -> str:
        """Het rapport bij een export, opgesteld vóór de export (de toestand van nu)."""
        return maak_rapport(
            werk.titel,
            uitvoer,
            datetime.now(),
            video.analyse(werk),
            video.keuze(werk),
            werk.namen,
            werk.maskers,
            video.fps(werk),
        )

    def uitvoernaam(self, pad: Path) -> str:
        """De naam van de export; met het bestandstype erin als er een video is met dezelfde
        naam maar een ander type (clip.mp4 en clip.mkv), zodat de ene de andere niet vervangt."""
        if any(b.suffix != pad.suffix and b.stem == pad.stem for b in self.invoer.pad.iterdir()):
            pad = pad.with_stem(f"{pad.stem}-{pad.suffix[1:]}")
        return uitvoerpad(pad).name

    def _niet_bezig(self) -> None:
        if self.taken.bezig:
            raise Bezig
