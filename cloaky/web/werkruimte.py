"""De werkruimte van de webversie: invoer, uitvoer, de geopende video en de lopende taak."""

import shutil
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import av

from cloaky import teksten
from cloaky.kern.analyse import Voortgang, analyseer
from cloaky.kern.batch import uitvoerpad, verwerk
from cloaky.kern.blur import Blurkeuze
from cloaky.kern.detector import Kwaliteit, extra_detectors, gedeelde_detector
from cloaky.kern.export import SenseTaak, exporteer, exporteer_sense
from cloaky.kern.maskervolgen import volg_masker
from cloaky.kern.project import STANDAARD_SOORTEN, Werk
from cloaky.kern.rapport import maak_rapport
from cloaky.kern.sense import export_wortel, open_bron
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

    def analyseer(
        self, kwaliteit: Kwaliteit, interval: int | None = None, stuk: tuple[int, int] | None = None
    ) -> Taak:
        """Zoekt de personen (en gekozen soorten) in de geopende video, of in een `stuk` ervan
        (eerste en laatste frame); `interval` None laat de analyse zelf kiezen."""
        video = self.geopend
        werk, soorten = video.werk, video.project.soorten
        if stuk and not 0 <= stuk[0] <= stuk[1] < video.lezer.aantal:
            raise ValueError("stuk buiten de video")

        def taak(voortgang: Voortgang) -> str | None:
            analyse = analyseer(
                werk.pad,
                gedeelde_detector(kwaliteit),
                interval,
                voortgang,
                extra_detectors(soorten),
                soorten,
                stuk,
            )
            if analyse is None:
                return None
            video.zet_analyse(werk, analyse, stuk)
            return ""

        return self.taken.start("analyse", taak)

    def volg(self, index: int, begin: int) -> Taak:
        """Laat een masker vanaf frame `begin` automatisch meebewegen met wat eronder zit."""
        video = self.geopend
        werk = video.werk
        if not 0 <= index < len(werk.maskers) or not 0 <= begin < video.lezer.aantal:
            raise ValueError("onbekend masker of frame")
        masker = werk.maskers[index]

        def taak(voortgang: Voortgang) -> str | None:
            # Een eigen bron: de beeldlezer van de pagina leest de zijne ondertussen verder
            with open_bron(werk.pad) as bron:
                nieuw = volg_masker(bron, masker, begin, voortgang)
            if nieuw is None:
                return None
            video.vervang_masker(werk, index, nieuw)
            return ""

        return self.taken.start("volg", taak)

    def batch(self, kwaliteit: Kwaliteit) -> Taak:
        """Analyseert en exporteert alle video's uit de invoermap met de algemene keuzes van de
        geopende video (zonder die: standaard); de resultaten komen in de uitvoermap."""
        paden = [p for p in self._video_paden() if not p.stem.endswith(teksten.EXPORT_SUFFIX)]
        if not paden:
            raise BestandsFout(vertaling.FOUT_NIETS_TE_EXPORTEREN)
        video = self._geopend
        keuze = Blurkeuze()
        if video:
            keuze = replace(video.keuze(), afwijkend={}, maskers=[], wissels={})
        soorten = video.project.soorten if video else STANDAARD_SOORTEN

        def taak(voortgang: Voortgang) -> str | None:
            klaar = verwerk(
                paden,
                gedeelde_detector(kwaliteit),
                extra_detectors(soorten),
                soorten,
                keuze,
                voortgang,
            )
            if klaar is None:
                return None
            # De resultaten staan naast hun origineel: verplaats ze naar de uitvoer
            for uit in klaar:
                for deel in (uit, uit.with_suffix(".txt")):
                    shutil.move(deel, self.uitvoer.pad / deel.name)
            return ", ".join(p.name for p in klaar)

        return self.taken.start("batch", taak)

    def _video_paden(self) -> list[Path]:
        """De losse video's in de invoermap (geen Sense-exports)."""
        return [self.invoer.pad / b.naam for b in self.invoer.lijst() if not b.map]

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
