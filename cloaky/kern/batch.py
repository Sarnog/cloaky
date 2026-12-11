"""Meerdere video's achter elkaar analyseren en exporteren, zonder tussenkomst."""

from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from cloaky import teksten
from cloaky.kern.analyse import Voortgang, analyseer
from cloaky.kern.blur import Blurkeuze
from cloaky.kern.bron import Videobron
from cloaky.kern.detector import Detector, Gemengd
from cloaky.kern.export import deel, exporteer
from cloaky.kern.rapport import maak_rapport
from cloaky.kern.typen import Soort


def uitvoerpad(pad: Path) -> Path:
    return pad.with_name(pad.stem + teksten.EXPORT_SUFFIX + ".mp4")


def verwerk(
    paden: Sequence[Path],
    detector: Detector | Gemengd,
    extra: Sequence[Detector],
    soorten: frozenset[Soort],
    keuze: Blurkeuze,
    voortgang: Voortgang,
) -> list[Path] | None:
    """Analyseert en exporteert elke video naar `<naam>_geblurd.mp4` naast het origineel.

    Een video waarvan de uitvoer al bestaat wordt overgeslagen (het origineel en eerdere uitvoer
    blijven dus ongemoeid). Naast elke uitvoer komt een rapport. Geeft de nieuwe bestanden terug,
    of None als de gebruiker annuleert.
    """
    te_doen = [p for p in paden if not uitvoerpad(p).exists()]
    aantallen = []
    for pad in te_doen:
        with Videobron(pad) as bron:
            aantallen.append(bron.aantal)
    # Analyse en export tellen elk één keer over alle frames
    totaal, gedaan = 2 * sum(aantallen), 0
    klaar: list[Path] = []
    for pad, aantal in zip(te_doen, aantallen, strict=True):
        analyse = analyseer(pad, detector, None, deel(voortgang, gedaan, totaal), extra, soorten)
        if analyse is None:
            return None
        uit = uitvoerpad(pad)
        if exporteer(pad, uit, analyse, keuze, deel(voortgang, gedaan + aantal, totaal)) is None:
            return None
        with Videobron(pad) as bron:
            fps = bron.fps
        rapport = maak_rapport(pad.name, uit.name, datetime.now(), analyse, keuze, {}, [], fps)
        uit.with_suffix(".txt").write_text(rapport, encoding="utf-8")
        gedaan += 2 * aantal
        klaar.append(uit)
    return klaar
