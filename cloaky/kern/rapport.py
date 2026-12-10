"""Rapport bij een export: wat er geblurd is, voor het eigen dossier (bv. AVG)."""

from collections.abc import Mapping, Sequence
from datetime import datetime

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Blurkeuze, Modus
from cloaky.kern.masker import Masker
from cloaky.kern.typen import PLAAT_BEGIN, is_kenteken

MODUS_TEKST = {Modus.PERSOON: "hele persoon", Modus.GEZICHT: "alleen gezicht", Modus.GEEN: "niet"}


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
    regels = [
        "Cloaky-rapport",
        f"Gemaakt op: {tijdstip:%d-%m-%Y %H:%M}",
        f"Bron: {bron}",
        f"Uitvoer: {uitvoer}",
        f"Standaard: {MODUS_TEKST[keuze.standaard]}; blurkracht: {keuze.sterkte.name.lower()}; "
        f"achtergrond omgekeerd: {'ja' if keuze.achtergrond else 'nee'}",
        f"Analyse: {analyse.apparaat}",
        "",
        "Personen en kentekens (van - tot, blur):",
    ]
    for i, (begin, einde) in sorted(analyse.bereiken().items()):
        naam = namen.get(i) or (
            f"Kenteken {i - PLAAT_BEGIN + 1}" if is_kenteken(i) else f"Persoon {i}"
        )
        modus = MODUS_TEKST[keuze.modus(i, begin)]
        wissels = sorted(keuze.wissels.get(i, ()))
        extra = f"; blur wisselt op {', '.join(_tijd(f, fps) for f in wissels)}" if wissels else ""
        regels.append(f"- {naam}: {_tijd(begin, fps)} - {_tijd(einde, fps)}, {modus}{extra}")
    regels += ["", "Handmatige maskers:"]
    for n, masker in enumerate(maskers, 1):
        gedrag = "geblurd" if masker.blurren else "blijft scherp (omkeren)"
        regels.append(
            f"- {masker.naam or f'Masker {n}'}: {masker.vorm.value}, "
            f"{_tijd(masker.van, fps)} - {_tijd(masker.tot, fps)}, {gedrag}"
        )
    return "\n".join(regels) + "\n"
