"""Automatisch onthouden wat er met een video gedaan is: analyse, keuzes, namen en maskers.

Per video (of Sense-camera) staat één klein projectbestand in `datamap()/analyses`, buiten de
installatiemap: een update of herinstallatie raakt het niet. De sleutel hangt alleen af van de
video zelf (grootte, wijzigingstijd en verspreide stukken inhoud), dus niet van de appversie,
het pad of de instellingen; een verplaatste of hernoemde kopie wordt zo ook herkend.
Compatibiliteit loopt via de versie van het projectformaat (zie project.py), dat oudere
bestanden bij het laden migreert.
"""

import hashlib
import logging
import os
import time
from contextlib import suppress
from pathlib import Path

from cloaky.kern.logboek import datamap
from cloaky.kern.project import EXTENSIE, Project, Werk, bewaar, laad

# Van elk bestand telt ook de inhoud mee: evenredig verspreid over het bestand (begin en eind
# inbegrepen) wordt een aantal stukken gelezen. Ander beeld met dezelfde grootte en tijd (bv. een
# teruggezette kopie) krijgt zo niet de analyse of maskers van het origineel, wat onge-blurde
# personen of verkeerd geplaatste maskers zou geven. Alles lezen kost bij grote opnames te veel.
MONSTERS = 32
MONSTER_BYTES = 16 * 1024
# Wat al zoveel dagen niet meer gebruikt is, wordt bij het bewaren van iets nieuws opgeruimd
BEWAAR_DAGEN = 180
_DAG_S = 86_400


def _map() -> Path:
    return datamap() / "analyses"


def _bestanden(pad: Path) -> list[Path]:
    """De bestanden die de video vormen: het bestand zelf, of alle fragmenten van een camera."""
    return sorted(pad.glob("*/*.Video.data")) if pad.is_dir() else [pad]


def _vingerafdruk(bestand: Path, hasj: "hashlib._Hash") -> None:
    """Voegt grootte, wijzigingstijd en verspreide stukken inhoud toe aan `hasj`."""
    status = bestand.stat()
    hasj.update(f"{status.st_size}:{status.st_mtime_ns}".encode())
    laatste = max(status.st_size - MONSTER_BYTES, 0)
    with bestand.open("rb") as invoer:
        for i in range(MONSTERS):
            invoer.seek(laatste * i // (MONSTERS - 1))
            hasj.update(invoer.read(MONSTER_BYTES))


def sleutel(pad: Path) -> str | None:
    """Herkenningsteken van de video; None als die (niet meer) bestaat."""
    hasj = hashlib.sha256()
    try:
        bestanden = _bestanden(pad)
        for bestand in bestanden:
            _vingerafdruk(bestand, hasj)
    except OSError:
        return None
    return hasj.hexdigest()[:32] if bestanden else None


def onthoud(werk: Werk) -> None:
    """Bewaart het werk aan een video, als er iets te bewaren valt (analyse of maskers)."""
    onthoud_project(Project([werk]))


def onthoud_project(project: Project) -> None:
    """Zoals `onthoud`, voor het werk aan één video met de instellingen van het project."""
    werk = project.werken[0]
    naam = sleutel(werk.pad)
    if naam is None or not (werk.analyse or werk.maskers):
        return
    map_ = _map()
    map_.mkdir(parents=True, exist_ok=True)
    try:
        bewaar(project, map_ / (naam + EXTENSIE))
    except OSError:
        logging.exception("Analyse onthouden mislukt")
        return
    _ruim_op(map_)


def herstel(pad: Path) -> Werk | None:
    """Het eerder bewaarde werk aan deze video, of None als er niets (bruikbaars) is."""
    project = herstel_project(pad)
    return project.werken[0] if project else None


def herstel_project(pad: Path) -> Project | None:
    """Zoals `herstel`, met de instellingen van het project (standaard, omkeren, soorten)."""
    naam = sleutel(pad)
    bestand = _map() / (naam + EXTENSIE) if naam else None
    if bestand is None or not bestand.is_file():
        return None
    try:
        project = laad(bestand)
        werk = project.werken[0]
    except (ValueError, IndexError):
        # Onleesbaar of van een nieuwere versie: laten staan kan niets goeds meer doen
        logging.warning("Onthouden analyse %s onbruikbaar, verwijderd", bestand.name)
        bestand.unlink(missing_ok=True)
        return None
    # Gebruik telt als verversing, zodat wat je nog opent niet verloopt
    with suppress(OSError):
        os.utime(bestand)
    werk.pad = pad
    return project


def _ruim_op(map_: Path) -> None:
    """Verwijdert onthouden werk dat langer dan BEWAAR_DAGEN niet gebruikt is."""
    grens = time.time() - BEWAAR_DAGEN * _DAG_S
    for bestand in map_.glob(f"*{EXTENSIE}"):
        with suppress(OSError):
            if bestand.stat().st_mtime < grens:
                bestand.unlink()
