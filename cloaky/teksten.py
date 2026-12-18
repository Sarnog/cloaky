"""Alle Nederlandse UI-teksten op één plek."""

from cloaky import BRONCODE_URL, __version__

APP_NAAM = "Cloaky"
VENSTERTITEL = f"{APP_NAAM} {__version__}"

MENU_HELP = "&Help"
MENU_OVER = f"&Over {APP_NAAM}"
MENU_SNELTOETSEN = "&Sneltoetsen en bediening"

# Help-venster: alle sneltoetsen en de bediening met de muis, per onderwerp (kop, regels)
HELP_TITEL = "Sneltoetsen en bediening"
HELP_ONDERWERPEN = (
    (
        "Bestand en bewerken",
        (
            ("Ctrl+O", "Video openen"),
            ("Ctrl+Shift+O", "Project openen"),
            ("Ctrl+S", "Project opslaan"),
            ("Ctrl+E", "Geblurde video exporteren"),
            ("Ctrl+Z / Ctrl+Y", "Ongedaan maken / opnieuw (maskers, namen en blurkeuzes)"),
            ("Esc", "Lopende analyse, export of tekening stoppen"),
        ),
    ),
    (
        "Afspelen en zoeken",
        (
            ("Spatie / Shift+spatie", "Afspelen of pauzeren / achteruit afspelen"),
            ("Pijl links / rechts", "Een frame terug of vooruit"),
            ("Shift+pijl links / rechts", "10 seconden terug of vooruit"),
            ("Home / End", "Naar het begin / einde"),
            ("[ en ]", "Langzamer en sneller afspelen (tot 16x)"),
            ("Ctrl+G / Ctrl+Shift+G", "Ga naar tijd / frame"),
            ("Ctrl+pijl links / rechts", "Vorige / volgende gebeurtenis (iemand komt of gaat)"),
        ),
    ),
    (
        "Beeld",
        (
            ("Scrollen of Ctrl+= / Ctrl+-", "Inzoomen en uitzoomen"),
            ("Ctrl+0", "Zoom herstellen"),
            (
                "Menu Beeld, Thema",
                "Licht, donker of automatisch (zoals het systeem); wordt onthouden",
            ),
            ("Rechter muisknop slepen", "Het beeld verschuiven (middelste knop kan ook)"),
        ),
    ),
    (
        "Personen, voertuigen en kentekens",
        (
            ("Klik", "Kiest de persoon, het voertuig of het kenteken onder de muis"),
            ("Kader slepen", "Kiest alles wat het kader raakt (Ctrl of Shift voegt toe)"),
            ("B of dubbelklik in het beeld", "Blurmodus van de keuze wisselen"),
            ("Ctrl+D", "Keuze opheffen"),
            ("Dubbelklik op een label of tijdlijnnaam", "Naam wijzigen"),
            ("Rechter muisknop op een kader", "Menu: naam wijzigen, blur aan/uit"),
        ),
    ),
    (
        "Handmatige maskers",
        (
            ("Object selecteren en volgen", "Kader om iets trekken: Cloaky blurt en volgt het"),
            ("Nieuw masker", "Ellips, rechthoek of veelhoek tekenen (Enter of dubbelklik sluit)"),
            ("Sleutelframe hier", "Vorm op dit frame opnieuw tekenen; ertussen schuift hij mee"),
            ("Gekozen masker slepen", "Verplaatst het (maakt een sleutelframe)"),
            ("Rechter muisknop op een masker", "Menu: naam wijzigen, volgen, verwijderen"),
        ),
    ),
)

# Over-venster: AGPL vraagt om een zichtbare licentievermelding met verwijzing naar de broncode
OVER_TITEL = f"Over {APP_NAAM}"
OVER_TEKST = f"""
<h3>{APP_NAAM} {__version__}</h3>
<p>Maakt gezichten en personen in opgenomen camerabeelden onherkenbaar.
Alles draait op deze pc; er gaat geen beeld de deur uit.</p>
<p>Vrije software onder de GNU Affero General Public License v3.0, zonder enige garantie.
Broncode: <a href="{BRONCODE_URL}">{BRONCODE_URL}</a></p>
"""
OVER_ONDERDELEN = "<p><b>Onderdelen</b><br>OpenVINO {openvino}<br>FFmpeg {ffmpeg}<br>Qt {qt}</p>"
OVER_APPARATEN = "<p><b>Rekenapparaten</b><br>{apparaten}</p>"
OVER_PRESTATIE = "<p><b>Laatste analyse</b><br>{prestatie}</p>"

# Foutmeldingen uit de kern
FOUT_GEEN_CPU = (
    "OpenVINO vindt geen enkel rekenapparaat, ook de CPU niet. "
    "De installatie is onvolledig: installeer Cloaky opnieuw."
)
FOUT_EXPORT_ZELFDE = "Kies een andere naam: het origineel mag niet overschreven worden."
FOUT_GEEN_ENCODER = "Er is geen videocodec beschikbaar om het resultaat mee op te slaan."
FOUT_EXPORT_BESTAAT = "Op die plek staat al een map met die naam: kies een andere plek."
FOUT_EXPORT_AANTAL = "De videocodec leverde een ander aantal beelden dan het origineel."
FOUT_SENSE_FORMAAT = "{naam} is geen Sense-opname die Cloaky kent (onbekende versie of beschadigd)."
FOUT_GEEN_SENSE = "In deze map staan geen Sense-opnamen (DivaStore-mappen)."
SENSE_CAMERA = "Camera {nr}"

# Hoofdvenster
LEGE_STAAT = "Open een video om te beginnen\n(Bestand > Video openen, Ctrl+O)"
MENU_BESTAND = "&Bestand"
MENU_OPENEN = "Video &openen…"
MENU_OPENEN_SENSE = "&Sense-export openen…"
MENU_PROJECT_OPENEN = "&Project openen…"
MENU_PROJECT_OPSLAAN = "Project &opslaan…"
KIES_PROJECT_OPEN = "Project openen"
KIES_PROJECT_OPSLAAN = "Project opslaan"
FILTER_PROJECT = "Cloaky-project (*.cloaky)"
KLAAR_PROJECT = "Project opgeslagen als {pad}."
FOUT_PROJECT = "Dit project kan niet geopend worden:\n{reden}"
MENU_BEWERKEN = "&Bewerken"
MENU_ONGEDAAN = "Ongedaan maken"
MENU_BLUR_SELECTIE = "Blur van selectie wisselen"
MENU_SELECTIE_WIS = "Selectie opheffen"
MENU_OPNIEUW = "Opnieuw"
MENU_VOLGENDE = "Volgende gebeurtenis"
MENU_VORIGE = "Vorige gebeurtenis"
MENU_BATCH = "&Batch: meerdere video's verwerken…"
KIES_BATCH = "Kies de video's om te blurren"
VRAAG_BATCH = (
    "{aantal} video's worden na elkaar geanalyseerd en geblurd, met de huidige instellingen "
    "(model, kentekens, blurkeuze). De uitvoer komt naast elk origineel als <naam>_geblurd.mp4, "
    "met een rapport. Doorgaan?"
)
BATCH_NIETS = "Van deze video's bestaat de geblurde versie al; er is niets te doen."
VOORTGANG_BATCH = "Batch: frame {gedaan} van {totaal} · {fps:.1f} fps"
KLAAR_BATCH = "Batch klaar: {aantal} video's geblurd."
CONTROLE_TITEL = "Controle voor het exporteren"
CONTROLE_VRAAG = (
    "Kijk deze sporen na: kort of onzeker (mogelijk een vergissing), of niet geblurd "
    "(dus herkenbaar in de export):\n\n{lijst}\n\nWil je ze eerst nakijken?"
)
CONTROLE_REGEL = "  · {naam} ({tijd}, {reden})"
CONTROLE_REDEN = {"kort": "heel kort", "onzeker": "onzeker", "ongeblurd": "niet geblurd"}
CONTROLE_TOCH = "Toch exporteren"
CONTROLE_NAKIJKEN = "Eerst nakijken"
STUK_BEGIN = "Vanaf hier"
STUK_EINDE = "Tot hier"
STUK_ALLES = "Hele video"
TIP_STUK = "Analyseer alleen het stuk tussen deze twee punten; de rest blijft zoals het was."
STUK_TEKST = "Stuk: {van} tot {tot}"
STUK_GEEN = "Stuk: de hele video"
STERKTE_NORMAAL = "Normaal"
STERKTE_FIJN = "Fijn (minder grof)"
STERKTE_STERK = "Sterk (grover)"
STERKTE_ZWART = "Zwart afdekken"
TIP_STERKTE = "Hoe grof er geblurd wordt, of helemaal zwart."
MENU_EXPORTEREN = "Geblurde video &exporteren…"
MENU_AFSLUITEN = "&Afsluiten"
KIES_VIDEO = "Kies een video"
KIES_SENSE = "Kies de map van de Sense-export (de map met Program en Data)"
KIES_EXPORT_MAP = "Kies waar de geblurde Sense-export komt te staan"
LABEL_CAMERA = "Camera"
CAMERA_KLAAR = "{naam} ✓"
VRAAG_ONGEANALYSEERD = (
    "Deze camera's zijn niet geanalyseerd en worden ongewijzigd (dus niet geblurd) "
    "meegekopieerd:\n{namen}\n\nDoorgaan?"
)
FILTER_VIDEO = "Video's (*.mp4 *.m4v *.mkv *.avi *.mov);;Alle bestanden (*)"
FILTER_EXPORT = "MP4-video (*.mp4)"
KIES_EXPORT = "Geblurde video opslaan"
EXPORT_SUFFIX = "_geblurd"
FOUT_OPENEN = "Deze video kan niet geopend worden:\n{reden}"
FOUT_TITEL = "Er ging iets mis"
KLAAR_EXPORT = "Opgeslagen als {pad} ({encoder}, {fps:.1f} fps)."
EXPORT_SENSE_SUFFIX = "_geblurd"
TIJD = "{nu} / {totaal} · frame {frame} / {frames}"
# Afspeelbalk: (knoptekst, tip) per knop, en de afspeelsnelheden
TIP_BEGIN = "Naar het begin (Home)"
TIP_TERUG_GROOT = "10 seconden terug (Shift+Pijl links)"
TIP_TERUG = "Een frame terug (Pijl links)"
TIP_VOORUIT = "Een frame vooruit (Pijl rechts)"
TIP_VOORUIT_GROOT = "10 seconden vooruit (Shift+Pijl rechts)"
TIP_EINDE = "Naar het einde (End)"
TIP_SPEEL = "Afspelen of pauzeren (spatie)"
TIP_SPEEL_TERUG = "Achteruit afspelen of pauzeren (Shift+spatie)"
TIP_SNELHEID = (
    "Afspeelsnelheid: in het midden normaal (1x), naar rechts sneller vooruit (groen), "
    "naar links achteruit (rood), tot 16x in stappen van 0,1. [ langzamer, ] sneller"
)
KNOP_NORMAAL = "1x"
TIP_NORMAAL = "Direct vooruit afspelen op normale snelheid (1x)"
KNOP_NORMAAL_TERUG = "-1x"
TIP_NORMAAL_TERUG = "Direct achteruit afspelen op normale snelheid (-1x)"
MENU_AFSPELEN = "&Afspelen"
MENU_SPRING_TIJD = "Ga naar tijd…"
MENU_SPRING_FRAME = "Ga naar frame…"
SPRING_TIJD_TITEL = "Ga naar tijd"
SPRING_TIJD_VRAAG = "Tijd (uu:mm:ss, mm:ss of seconden):"
SPRING_FRAME_TITEL = "Ga naar frame"
SPRING_FRAME_VRAAG = "Framenummer (1 tot {frames}):"
MENU_LUS = "Herhalen"
MENU_SNELHEID_OMHOOG = "Sneller"
MENU_SNELHEID_OMLAAG = "Langzamer"
MODEL_LADEN = "Model laden…"
VOORTGANG_ANALYSE = "Analyseren: frame {gedaan} van {totaal} · {fps:.1f} fps"
VOORTGANG_EXPORT = "Exporteren: frame {gedaan} van {totaal} · {fps:.1f} fps"
ANNULEREN = "Annuleren"
TIP_ANNULEREN = "Stopt de lopende analyse of export (Esc); er blijft niets half achter"
STOPPEN = "Bezig met stoppen..."
GEANNULEERD = "Geannuleerd."
TAAK_BEZIG = "Er loopt al een taak: wacht tot die klaar is of annuleer hem eerst."
HERSTELD = "Eerder onthouden analyse en keuzes teruggezet."
KLAAR_ANALYSE = "Analyse klaar. Gevonden personen: {aantal}."
PRESTATIE = "{apparaat} · {fps:.1f} fps"
GEEN_PRESTATIE = "Nog geen analyse"

# Zijpaneel
KNOP_ANALYSEREN = "Video analyseren"
KNOP_EXPORTEREN = "Geblurde video exporteren"
LABEL_DETECTIE = "Detectie-interval"
DETECTIE_KEUZES = (
    ("Automatisch (aanbevolen)", None),
    ("Elk frame", 1),
    ("Om de 2 frames", 2),
    ("Om de 4 frames", 4),
)
LABEL_MODEL = "Detectiemodel"
MODEL_GEMENGD = "Gemengd (aanbevolen)"
MODEL_SNEL = "Snel"
MODEL_NAUWKEURIG = "Nauwkeurig (trager)"
TIP_MODEL = (
    "Snel: klein model. Nauwkeurig: groot model, vindt meer verre personen maar is ruim twee "
    "keer trager. Gemengd: het kleine model overal, het grote waar beweging of een persoon is."
)
LABEL_APPARAAT = "Rekenapparaat"
APPARAAT_AUTOMATISCH = "Automatisch (aanbevolen)"
APPARAAT_GEKOZEN = (
    "Rekenapparaat gewijzigd; de modellen worden opnieuw geladen voor de volgende analyse."
)
TIP_APPARAAT = (
    "Automatisch meet Cloaky de processor en alle (Intel-)videokaarten en kiest de snelste, "
    "ook alles samen. Kies hier een vast apparaat om dat te forceren; dat geldt vanaf de "
    "volgende analyse."
)
LABEL_BLUR = "Blurren (standaard voor iedereen)"
BLUR_PERSOON = "Hele personen"
BLUR_GEZICHT = "Alleen gezichten"
BLUR_GEEN = "Niet blurren"
BLUR_STANDAARD = "Standaard"
TIP_STANDAARD = "Geldt voor elke persoon die hieronder op Standaard staat."
LABEL_SOORTEN = "Ook zoeken en blurren"
# Vinkje per soort naast personen (sleutel: de naam van de Soort)
SOORT_KEUZE = {
    "KENTEKEN": "Kentekens",
    "FIETS": "Fietsen",
    "MOTOR": "Brommers en motoren",
    "AUTO": "Auto's",
    "VRACHT": "Vrachtwagens en bussen",
}
TIP_SOORT = (
    "Zoekt deze soort mee en blurt hem helemaal. Elke soort kost extra rekentijd en staat in "
    "de lijst als 'Fiets 1', 'Auto 2'... Een soort die je na de analyse aanvinkt, wordt pas "
    "gevonden bij een nieuwe analyse; uitvinken werkt direct."
)
ACHTERGROND = "Omkeren: ook de achtergrond blurren"
TIP_ACHTERGROND = (
    "Het hele beeld wordt geblurd. Personen die op Niet blurren staan blijven scherp, personen "
    "op Alleen gezichten blijven scherp met een geblurd gezicht."
)
VOORVERTONING = "Blur tonen in beeld"
KADERS = "Kaders om personen tonen"
NAMEN = "Namen bij de kaders tonen (uit: alleen het nummer)"
# Label bij een kader: het nummer (uniek per kader), met of zonder naam
MENU_NAAM = "Naam wijzigen..."
HERNOEM_TITEL = "Naam wijzigen"
HERNOEM_VRAAG = "Nieuwe naam (leeg = standaardnaam):"
KADER_NUMMER = "{nr}"
KADER_LABEL = "{nr} · {naam}"
MASKER_NUMMER = "M{nr}"
LABEL_PERSONEN = "Personen en hun blurmodus"
# Standaardnaam per soort (sleutel: de naam van de Soort), met het nummer binnen die soort
SOORT_NAAM = {
    "PERSOON": "Persoon {nr}",
    "KENTEKEN": "Kenteken {nr}",
    "FIETS": "Fiets {nr}",
    "MOTOR": "Motor {nr}",
    "AUTO": "Auto {nr}",
    "VRACHT": "Vrachtwagen {nr}",
}
TIJDSPAN = "{van} tot {tot}"
TIP_NAAM = "Klik op de naam om hem te wijzigen."
KNOP_STANDAARD = "Alles op Standaard"
KNOP_WISSEL = "Blur hier aan/uit"
TIP_WISSEL = (
    "Kies een persoon en klik op het frame waar zijn blur moet stoppen; klik op een later frame "
    "weer om hem weer te blurren. Het kader wordt grijs waar de blur uit staat."
)
TIP_PERSONEN = (
    "Klik een persoon in het beeld of trek een kader om meerdere personen te kiezen (Ctrl of "
    "Shift voegt toe). Dubbelklik in het beeld of druk op B om de blurmodus van de keuze te "
    "wisselen. Dubbelklik in deze lijst om naar de persoon te springen."
)

# Handmatige maskers en zoomen
LABEL_MASKERS = "Maskers (handmatig)"
MASKER_NIEUW = "Nieuw masker"
MASKER_SLEUTEL = "Sleutelframe hier"
MASKER_OBJECT = "Object selecteren en volgen"
TIP_MASKER_OBJECT = (
    "Trek een kader om een persoon of voorwerp (ook iets wat de analyse mist): Cloaky blurt het "
    "en volgt het automatisch vanaf dit frame."
)
MASKER_VOLG = "Volg automatisch"
TIP_MASKER_VOLG = "Laat het masker vanaf dit frame meebewegen met wat eronder zit."
VOORTGANG_VOLGEN = "Masker volgen: frame {gedaan} van {totaal} · {fps:.1f} fps"
MASKER_BEGIN = "Begint hier"
MASKER_EINDE = "Eindigt hier"
MASKER_VERWIJDER = "Verwijderen"
MASKER_BLURREN = "Blurren (uit: blijft scherp bij Omkeren)"
MASKER_NAAM = "Masker {nr}"
MASKER_INFO = "{vorm}  ·  {van} tot {tot}"
TIP_MASKERS = (
    "Een masker blurt een zelfgetekend gebied. Zet op een ander frame een sleutelframe om het "
    "te laten meebewegen: ertussen schuift de vorm mee."
)
VORMEN = {"ellips": "Ellips", "rechthoek": "Rechthoek", "veelhoek": "Veelhoek"}
TEKEN_SLEPEN = "Sleep in het beeld om het masker te tekenen. Esc stopt."
TEKEN_KLIKKEN = "Klik de hoekpunten in het beeld; dubbelklik of Enter sluit de vorm. Esc stopt."
MENU_BEELD = "&Beeld"
MENU_INZOOMEN = "Inzoomen"
MENU_UITZOOMEN = "Uitzoomen"
MENU_ZOOM_HERSTEL = "Zoom herstellen"
MENU_THEMA = "&Thema"
# Per thema (naam in gui/thema.py) de tekst in het menu
THEMA_NAMEN = {
    "AUTOMATISCH": "Automatisch (zoals het systeem)",
    "LICHT": "Licht",
    "DONKER": "Donker",
}
