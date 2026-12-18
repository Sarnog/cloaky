"""Gebruikersinstellingen (thema, taal) in één klein ini-bestand in de datamap.

Bewust zonder Qt, zodat ook de teksten er vóór het opstarten van de GUI bij kunnen. De setup
schrijft de gekozen installatietaal in hetzelfde bestand (sectie General, sleutel taal).
"""

from configparser import ConfigParser
from pathlib import Path

from cloaky.kern.logboek import datamap

SECTIE = "General"


def _pad() -> Path:
    return datamap() / "instellingen.ini"


def lees(sleutel: str) -> str | None:
    """De bewaarde waarde, of None als die er niet is (ook bij een ontbrekend of kapot bestand)."""
    ini = ConfigParser()
    try:
        ini.read(_pad(), encoding="utf-8")
        return ini.get(SECTIE, sleutel, fallback=None)
    except Exception:
        return None


def schrijf(sleutel: str, waarde: str) -> None:
    """Bewaart één waarde en laat de rest van het bestand ongemoeid."""
    ini = ConfigParser()
    ini.read(_pad(), encoding="utf-8")
    ini[SECTIE] = {**(ini[SECTIE] if ini.has_section(SECTIE) else {}), sleutel: waarde}
    _pad().parent.mkdir(parents=True, exist_ok=True)
    with _pad().open("w", encoding="utf-8") as bestand:
        ini.write(bestand)
