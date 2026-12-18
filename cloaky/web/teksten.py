"""Alle teksten van de webversie. De pagina haalt ze op via /api/teksten; HTML en JavaScript
bevatten zelf geen zichtbare tekst. Wat de app al kent (soortnamen, controle-redenen) komt uit
`cloaky.teksten`, zodat beide versies dezelfde woorden gebruiken."""

from cloaky import teksten as app

START = "Cloaky webversie draait. Open deze link (met het toegangstoken): {adres}"
WAARSCHUWING_ONVERSLEUTELD = (
    "Let op: deze verbinding is niet versleuteld. Gebruik --tls-cert en --tls-sleutel, of zet "
    "Cloaky achter een omgekeerde proxy met https, zodra andere pc's erbij kunnen."
)
GEEN_TOEGANG = (
    "Geen toegang. Open de link met het token die Cloaky bij het starten toonde "
    "(of stuur het token mee als 'Authorization: Bearer <token>')."
)
FOUT_INVOER = "De gegevens kloppen niet."
FOUT_NAAM = "Deze bestandsnaam of dit bestandstype is niet toegestaan."
FOUT_NIET_GEVONDEN = "Niet gevonden."
FOUT_BESTAAT_AL = "Er staat al een bestand met deze naam. Verwijder dat eerst."
FOUT_SCHIJF_VOL = "Er is niet genoeg schijfruimte op de server."
FOUT_BEZIG = "Er loopt al een analyse of export. Wacht tot die klaar is of annuleer hem."
FOUT_GEEN_VIDEO = "Er is nog geen video geopend."
FOUT_NIETS_TE_EXPORTEREN = "Analyseer de video of teken eerst een masker."
FOUT_OPENEN = app.FOUT_OPENEN

# Per tekst de sleutel waaronder de pagina hem opvraagt
PAGINA = {
    "titel": "Cloaky",
    "ondertitel": "Maakt personen in camerabeelden onherkenbaar, volledig offline",
    "video": "Video",
    "kies_bestand": "Video uploaden",
    "upload_bezig": "Uploaden: {percentage}%",
    "upload_klaar": "{naam} is geüpload.",
    "geen_video": "Upload een video, of zet er een in de invoermap van de server.",
    "openen": "Openen",
    "verwijderen": app.MASKER_VERWIJDER,
    "downloaden": "Downloaden",
    "analyse": "Analyseren",
    "detectiemodel": app.LABEL_MODEL,
    "model_snel": app.MODEL_SNEL,
    "model_gemengd": app.MODEL_GEMENGD,
    "model_nauwkeurig": app.MODEL_NAUWKEURIG,
    "ook_zoeken": app.LABEL_SOORTEN,
    "analyseer": "Video analyseren",
    "blurren": "Blurren",
    "standaard": app.LABEL_BLUR,
    "modus_persoon": app.BLUR_PERSOON,
    "modus_gezicht": app.BLUR_GEZICHT,
    "modus_geen": app.BLUR_GEEN,
    "modus_standaard": "Standaard volgen",
    "sterkte": "Blurkracht",
    "sterkte_FIJN": app.STERKTE_FIJN,
    "sterkte_NORMAAL": app.STERKTE_NORMAAL,
    "sterkte_STERK": app.STERKTE_STERK,
    "sterkte_ZWART": app.STERKTE_ZWART,
    "omkeren": app.ACHTERGROND,
    "personen": app.LABEL_PERSONEN,
    "geen_personen": "Nog niets gevonden: analyseer de video.",
    "maskers": app.LABEL_MASKERS,
    "masker_rechthoek": "Rechthoek tekenen",
    "masker_ellips": "Ellips tekenen",
    "masker_hulp": "Kies een vorm en sleep in het beeld; het masker loopt tot het einde.",
    "masker_eindigt": app.MASKER_EINDE,
    "masker_blurren": app.MASKER_BLURREN,
    "masker_naam": app.MASKER_NAAM,
    "export": "Exporteren",
    "exporteer": "Geblurde video exporteren",
    "voorbeeld": "Voorbeeld met blur",
    "annuleren": app.ANNULEREN,
    "analyse_voortgang": "Analyseren: frame {gedaan} van {totaal}",
    "export_voortgang": "Exporteren: frame {gedaan} van {totaal}",
    "model_laden": app.MODEL_LADEN,
    "geannuleerd": app.GEANNULEERD,
    "analyse_klaar": "Analyse klaar.",
    "export_klaar": "Klaar: {naam}",
    "controle_titel": "Let op voor het exporteren:",
    "controle_toch": app.CONTROLE_TOCH,
    "controle_nakijken": app.CONTROLE_NAKIJKEN,
    "uitvoer": "Uitvoer",
    "geen_uitvoer": "Nog geen geblurde video's.",
    "afspelen": "Afspelen",
    "pauzeer": "Pauze",
    "vorig_frame": "Een frame terug",
    "volgend_frame": "Een frame vooruit",
    "privacy": "Alles draait op deze server; er gaat geen beeld naar derden.",
    "fout_netwerk": "De server is niet bereikbaar.",
}

# Wat de app al in het Nederlands zegt, voor de lijst met soorten en de controle
GEDEELD = {
    "soort_naam": app.SOORT_NAAM,
    "soort_keuze": app.SOORT_KEUZE,
    "controle_reden": app.CONTROLE_REDEN,
}


def voor_browser() -> dict[str, object]:
    """Alles wat de pagina nodig heeft, in één antwoord."""
    return {**PAGINA, **GEDEELD}
