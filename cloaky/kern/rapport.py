"""Rapport bij een export: wat er geblurd is, voor het eigen dossier (bv. AVG)."""

from collections.abc import Mapping, Sequence
from datetime import datetime

from cloaky import teksten
from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Blurkeuze
from cloaky.kern.masker import Masker
from cloaky.kern.typen import standaardnaam


def _tijd(frame: int, fps: float) -> str:
    seconden = frame / fps
    return f"{int(seconden) // 3600}:{int(seconden) // 60 % 60:02d}:{seconden % 60:04.1f}"


def maak_rapport(
    bron: str,
    uitvoer: str,
    tijdstip: datetime,
    analyse: Analyse,
    keuze: Blurkeuze,
    namen: Mapping[int, str],
    maskers: Sequence[Masker],
    fps: float,
) -> str:
    """Tekst met de instellingen en per persoon, kenteken en masker wat er geblurd is."""
    modus_tekst = teksten.RAPPORT_MODUS
    regels = [
        teksten.RAPPORT_TITEL,
        teksten.RAPPORT_GEMAAKT.format(tijdstip=tijdstip),
        teksten.RAPPORT_BRON.format(bron=bron),
        teksten.RAPPORT_UITVOER.format(uitvoer=uitvoer),
        teksten.RAPPORT_INSTELLINGEN.format(
            standaard=modus_tekst[keuze.standaard.name],
            sterkte=keuze.sterkte.name.lower(),
            achtergrond=teksten.RAPPORT_JA if keuze.achtergrond else teksten.RAPPORT_NEE,
        ),
        teksten.RAPPORT_ANALYSE.format(apparaat=analyse.apparaat),
        "",
        teksten.RAPPORT_PERSONEN,
    ]
    for i, (begin, einde) in sorted(analyse.bereiken().items()):
        naam = namen.get(i) or standaardnaam(i)
        modus = modus_tekst[keuze.modus(i, begin).name]
        wissels = sorted(keuze.wissels.get(i, ()))
        extra = (
            teksten.RAPPORT_WISSELT.format(tijden=", ".join(_tijd(f, fps) for f in wissels))
            if wissels
            else ""
        )
        regels.append(f"- {naam}: {_tijd(begin, fps)} - {_tijd(einde, fps)}, {modus}{extra}")
    regels += ["", teksten.RAPPORT_MASKERS]
    for n, masker in enumerate(maskers, 1):
        gedrag = teksten.RAPPORT_GEBLURD if masker.blurren else teksten.RAPPORT_SCHERP
        naam = masker.naam or teksten.MASKER_NAAM.format(nr=n)
        regels.append(
            f"- {naam}: {teksten.VORMEN[masker.vorm.value]}, "
            f"{_tijd(masker.van, fps)} - {_tijd(masker.tot, fps)}, {gedrag}"
        )
    return "\n".join(regels) + "\n"
