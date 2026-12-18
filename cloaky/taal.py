"""Talen: één JSON-bestand per taal in cloaky/talen/, Nederlands als bron en terugval.

Een taal toevoegen = een bestand <code>.json naast de andere zetten (zelfde sleutels als nl.json,
plus "_naam": de taal in zijn eigen woorden). De taalkeuze, het menu en de setup-tekst komen er
vanzelf bij; er hoeft geen code te veranderen.
"""

import ctypes
import json
import locale
import os
import re
import subprocess
import sys
from functools import cache
from importlib.resources import files
from typing import Any

from cloaky import BRONCODE_URL, __version__
from cloaky.kern import instellingen

STANDAARD = "nl"
SLEUTEL = "taal"
# Omgevingsvariabele om een taal af te dwingen (tests, ondersteuning)
OMGEVING = "CLOAKY_TAAL"
APP_NAAM = "Cloaky"
# In elke tekst worden deze tekens vervangen; zo staat de naam, versie en bronlink maar één keer
VERVANGINGEN = {"{app}": APP_NAAM, "{versie}": __version__, "{broncode}": BRONCODE_URL}
NAAM_SLEUTEL = "_naam"

_actief = ""


def _vervang(waarde: Any) -> Any:
    """De vaste tekens in alle teksten (ook in lijsten en woordenboeken) invullen."""
    if isinstance(waarde, str):
        for teken, tekst in VERVANGINGEN.items():
            waarde = waarde.replace(teken, tekst)
        return waarde
    if isinstance(waarde, list):
        return [_vervang(w) for w in waarde]
    if isinstance(waarde, dict):
        return {k: _vervang(w) for k, w in waarde.items()}
    return waarde


def _samenvoegen(bron: dict[str, Any], eigen: dict[str, Any]) -> dict[str, Any]:
    """De bron met de eigen teksten erover; geneste woordenboeken per sleutel (bv. per soort)."""
    return {
        k: _samenvoegen(w, eigen[k])
        if isinstance(w, dict) and isinstance(eigen.get(k), dict)
        else eigen.get(k, w)
        for k, w in bron.items()
    }


@cache
def catalogus(code: str) -> dict[str, Any]:
    """Alle teksten van een taal; ontbrekende sleutels vallen terug op het Nederlands."""
    bestand = files("cloaky").joinpath("talen", f"{code}.json")
    eigen: dict[str, Any] = _vervang(json.loads(bestand.read_text(encoding="utf-8")))
    return eigen if code == STANDAARD else _samenvoegen(catalogus(STANDAARD), eigen)


def beschikbaar() -> dict[str, str]:
    """Code en eigen naam van elke taal, op code gesorteerd."""
    bestanden = sorted(files("cloaky").joinpath("talen").iterdir(), key=lambda b: b.name)
    return {b.name[:-5]: catalogus(b.name[:-5])[NAAM_SLEUTEL] for b in bestanden}


def _systeemtaal() -> str:
    """Tweeletterige taalcode van het systeem ('nl-NL' en 'en_US.UTF-8' geven nl en en)."""
    if sys.platform == "win32":
        buffer = ctypes.create_unicode_buffer(85)
        ctypes.windll.kernel32.GetUserDefaultLocaleName(buffer, len(buffer))  # type: ignore[attr-defined,unused-ignore]
        naam = buffer.value
    elif sys.platform == "darwin":
        # Een app die vanuit het Dock start heeft geen LANG; de systeemvoorkeur staat in de defaults
        uitvoer = subprocess.run(
            ["defaults", "read", "-g", "AppleLanguages"], capture_output=True, text=True
        ).stdout
        naam = _eerste_macos_taal(uitvoer)
    else:
        naam = locale.getlocale()[0] or os.environ.get("LANG", "")
    return naam[:2].lower()


def _eerste_macos_taal(defaults: str) -> str:
    """Eerste taal uit de uitvoer van `defaults read -g AppleLanguages` ('(\n "nl-NL",\n ...)')."""
    gevonden = re.search(r'"?([A-Za-z]{2,3}(?:-[A-Za-z0-9-]+)?)"?\s*[,)]', defaults)
    return gevonden.group(1) if gevonden else ""


def gekozen_taal() -> str:
    """Omgeving, dan de bewaarde keuze, dan de systeemtaal, en anders Nederlands."""
    for code in (os.environ.get(OMGEVING), instellingen.lees(SLEUTEL), _systeemtaal()):
        if code in beschikbaar():
            return code
    return STANDAARD


def zet(code: str) -> None:
    """Schakelt de actieve taal om (zonder te bewaren)."""
    global _actief
    _actief = code


def tekst(naam: str) -> Any:
    """De tekst met deze sleutel in de actieve taal."""
    global _actief
    _actief = _actief or gekozen_taal()
    return catalogus(_actief)[naam]


def bewaar(code: str) -> None:
    """Onthoudt de keuze voor de volgende start."""
    instellingen.schrijf(SLEUTEL, code)
