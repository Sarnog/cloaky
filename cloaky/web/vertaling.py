"""Teksten van de webversie, in de taal van de bezoeker.

De teksten staan in de taalbestanden (cloaky/talen/<code>.json, zie taal.py): wat de app al zegt
onder zijn eigen sleutel, de rest onder "WEB". De pagina haalt ze op via /api/teksten en bevat
zelf geen tekst. De server vertaalt niets per verzoek: een fout gaat als sleutel naar de pagina
(zie de FOUT_-sleutels), die hem in de taal van de bezoeker toont. Alleen wat op de server zelf
verschijnt (de startmelding, het rapport bij een export) volgt de taal van de server.
"""

from typing import Any

from cloaky import taal

# De sleutels van foutmeldingen: de server stuurt ze, de pagina vertaalt ze
FOUT_INVOER = "fout_invoer"
FOUT_NAAM = "fout_naam"
FOUT_NIET_GEVONDEN = "fout_niet_gevonden"
FOUT_BESTAAT_AL = "fout_bestaat_al"
FOUT_SCHIJF_VOL = "fout_schijf_vol"
FOUT_BEZIG = "fout_bezig"
FOUT_GEEN_VIDEO = "fout_geen_video"
FOUT_NIETS_TE_EXPORTEREN = "fout_niets_te_exporteren"
FOUT_OPENEN = "fout_openen"
FOUT_GEEN_SENSE = "fout_geen_sense"

# Pagina-sleutel naar de sleutel waaronder de app dezelfde tekst al heeft
UIT_APP = {
    FOUT_OPENEN: "FOUT_OPENEN",
    FOUT_GEEN_SENSE: "FOUT_GEEN_SENSE",
    "verwijderen": "MASKER_VERWIJDER",
    "detectiemodel": "LABEL_MODEL",
    "model_snel": "MODEL_SNEL",
    "model_gemengd": "MODEL_GEMENGD",
    "model_nauwkeurig": "MODEL_NAUWKEURIG",
    "ook_zoeken": "LABEL_SOORTEN",
    "standaard": "LABEL_BLUR",
    "modus_persoon": "BLUR_PERSOON",
    "modus_gezicht": "BLUR_GEZICHT",
    "modus_geen": "BLUR_GEEN",
    "sterkte_FIJN": "STERKTE_FIJN",
    "sterkte_NORMAAL": "STERKTE_NORMAAL",
    "sterkte_STERK": "STERKTE_STERK",
    "sterkte_ZWART": "STERKTE_ZWART",
    "omkeren": "ACHTERGROND",
    "personen": "LABEL_PERSONEN",
    "maskers": "LABEL_MASKERS",
    "masker_eindigt": "MASKER_EINDE",
    "masker_blurren": "MASKER_BLURREN",
    "masker_naam": "MASKER_NAAM",
    "annuleren": "ANNULEREN",
    "interval": "LABEL_DETECTIE",
    "interval_keuzes": "DETECTIE_KEUZES",
    "apparaat": "LABEL_APPARAAT",
    "apparaat_automatisch": "APPARAAT_AUTOMATISCH",
    "apparaat_gekozen": "APPARAAT_GEKOZEN",
    "stuk_begin": "STUK_BEGIN",
    "stuk_einde": "STUK_EINDE",
    "stuk_alles": "STUK_ALLES",
    "stuk_tip": "TIP_STUK",
    "stuk_tekst": "STUK_TEKST",
    "stuk_geen": "STUK_GEEN",
    "over_tekst": "OVER_TEKST",
    "over_apparaten": "OVER_APPARATEN",
    "over_titel": "OVER_TITEL",
    "ongeanalyseerd": "VRAAG_ONGEANALYSEERD",
    "model_laden": "MODEL_LADEN",
    "geannuleerd": "GEANNULEERD",
    "controle_toch": "CONTROLE_TOCH",
    "controle_nakijken": "CONTROLE_NAKIJKEN",
    # Groepen per soort of reden
    "soort_naam": "SOORT_NAAM",
    "soort_keuze": "SOORT_KEUZE",
    "controle_reden": "CONTROLE_REDEN",
}


def tekst(sleutel: str) -> str:
    """Een tekst van de webversie in de taal van de server (voor wat op de server verschijnt)."""
    waarde: str = taal.tekst("WEB")[sleutel]
    return waarde


def voor_browser(code: str) -> dict[str, Any]:
    """Alle teksten die de pagina nodig heeft, in één antwoord, in taal `code`."""
    catalogus = taal.catalogus(code)
    return {**catalogus["WEB"], **{naam: catalogus[sleutel] for naam, sleutel in UIT_APP.items()}}
