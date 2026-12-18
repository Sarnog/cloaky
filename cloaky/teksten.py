"""Toegang tot alle UI-teksten: `teksten.<NAAM>` geeft de tekst in de actieve taal.

De teksten staan per taal in cloaky/talen/<code>.json (zie taal.py); Nederlands is de bron.
Een sleutel die in een code niet voorkomt, geeft een AttributeError, net als een gewone constante.
"""

from typing import Any

from cloaky import taal

APP_NAAM = taal.APP_NAAM


def __getattr__(naam: str) -> Any:
    try:
        return taal.tekst(naam)
    except KeyError:
        raise AttributeError(naam) from None
