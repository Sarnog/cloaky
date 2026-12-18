# Cloaky

*[English version](README.en.md)*

Cloaky is een app voor Windows 11 en macOS (Apple Silicon) die gezichten of complete personen in opgenomen camerabeelden onherkenbaar maakt. Je kiest wie geblurd wordt; Cloaky volgt die personen over alle frames en exporteert een nieuwe video. Het origineel blijft onaangeroerd.

> **Status:** werkend en in ontwikkeling. Cloaky opent video's en Sense-exports, vindt en volgt personen, kentekens en voertuigen, laat je kiezen wat geblurd wordt (ook met handmatige maskers), toont een tijdlijn en exporteert een geblurde video (met geluid) of een complete geblurde Sense-export. Nog niet met echte opnames getest: H.265 in Sense-exports, HEVC-export boven 4K en geluid in Sense-exports.

## Installeren

Download `Cloaky-<versie>-setup.exe` bij de [laatste release](https://github.com/Sarnog/cloaky/releases) en start hem. De setup bevat alles (Python, Qt, OpenVINO, FFmpeg) en werkt zonder internet; Python hoeft niet op de pc te staan. Standaard installeert Cloaky alleen voor de huidige gebruiker, zonder beheerdersrechten. Verwijderen gaat via *Instellingen > Apps*.

*Help > Over Cloaky* toont de geladen onderdelen, de gevonden rekenapparaten (CPU en iGPU) en het apparaat en de snelheid (frames per seconde) van de laatste analyse. Cloaky meet bij de start iGPU, CPU en beide samen (de tegels van een beeld worden dan over beide verdeeld) en kiest de snelste. Zitten er meer Intel-GPU's in (bv. iGPU en Arc), dan worden ze allemaal gemeten en ook samen gebruikt. Wil je een vast apparaat, kies het dan in het zijpaneel onder *Rekenapparaat*. Nvidia- en AMD-kaarten worden voor het herkennen niet gebruikt (OpenVINO ondersteunt alleen Intel), maar wel voor het exporteren (NVENC en AMF, mits aanwezig). Bij *Detectie > Automatisch* detecteert het alleen zo vaak als de pc bijhoudt en volgt het de personen daartussen, zodat ook een oudere laptop (bv. i5 8e generatie) het aankan.

### macOS (Apple Silicon)

Download `Cloaky-<versie>-macos-arm64.dmg` bij de release, open hem en sleep Cloaky naar *Programma's*. Ook deze bevat alles en werkt zonder internet. Intel-Macs worden niet ondersteund: OpenVINO 2026 heeft daar geen versie meer voor. Het analyseren draait op de CPU van de Apple-chip (OpenVINO kent daar geen GPU), exporteren gebruikt de video-encoder van de chip (VideoToolbox) en anders libx264.

De app is niet genotariseerd (dat vraagt een betaald Apple-ontwikkelaarsaccount), dus macOS meldt bij de eerste start dat de app niet geverifieerd is. Open hem dan met de rechter muisknop > *Open* > *Open*, of onder *Systeeminstellingen > Privacy en beveiliging > Toch openen*. Dat is eenmalig. Gegevens (modelcache, logboek, onthouden analyses) staan in `~/Library/Application Support/Cloaky`.

## Talen

Cloaky is er in het Nederlands, Engels, Duits en Frans. De setup vraagt om een taal en die wordt ook de taal van de app; zonder keuze volgt Cloaky de taal van Windows of macOS en valt terug op Nederlands. Wisselen kan altijd via *Beeld > Taal* (geldt na een herstart). Ook het rapport bij een export staat in de gekozen taal.

## Privacy (AVG)

- **Volledig offline.** Geen netwerkverkeer, geen telemetrie, geen updates of modeldownloads tijdens gebruik.
- **Geen beeld de deur uit.** Alles draait op de eigen pc; modellen gaan met de installer mee. Cloaky bewaart alleen modelcache, de gekozen rekenopstelling en meetgegevens in `%LOCALAPPDATA%\Cloaky` (macOS: `~/Library/Application Support/Cloaky`), nooit beeld.
- **Geen camerabeelden in deze repo.** `.gitignore` en een pre-commit-controle weren video's, Sense-exports en projectdata.

## Gebruik

1. *Bestand > Video openen* (MP4, M4V, MKV, AVI, MOV), of *Bestand > Sense-export openen* (zie hieronder).
2. Kies het *Detectiemodel* (Snel, Gemengd of Nauwkeurig) en *Video analyseren*: Cloaky vindt de personen en volgt ze. *Gemengd* gebruikt het kleine model overal en het grote model waar beweging of een persoon is.
3. Kies onder *Blurren* wat er standaard met iedereen gebeurt (hele personen, alleen gezichten of niet blurren). Per persoon kun je daarvan afwijken in de lijst, of in het beeld: klik een persoon of trek een kader om meerdere personen te kiezen (Ctrl of Shift voegt toe), en dubbelklik of druk op B om hun blurmodus te wisselen. Met *Omkeren* wordt ook de achtergrond geblurd: zet dan de personen die zichtbaar moeten blijven op *Niet blurren*.
4. Mist het model iets (bv. iemand ver weg)? Teken een **masker**: *Nieuw masker* (ellips, rechthoek of veelhoek) en sleep of klik in het beeld. Ga naar een ander frame en kies *Sleutelframe hier* om de vorm opnieuw te tekenen: ertussen schuift het masker mee. *Begint hier* en *Eindigt hier* begrenzen het masker. *Help > Sneltoetsen en bediening* (F1) toont alle sneltoetsen en muisbediening; er verschijnen geen tipballonnen meer boven het beeld. Scrollen zoomt in het beeld, de rechter muisknop verschuift het (menu *Beeld*: Ctrl+= , Ctrl+- en Ctrl+0).
Wil je een automatisch gevonden persoon in een stuk van de video juist niet blurren? Kies hem in de lijst en klik op een frame *Blur hier aan/uit*; op een later frame weer om de blur te hervatten.
5. Onder het beeld zit de afspeelbalk: begin/einde, 10 seconden en 1 frame terug of vooruit (ook met pijltoetsen, Shift+pijl, Home en End), een snelheidsschuif (midden is normaal, rechts sneller vooruit in groen, links achteruit in rood, tot 16x in stappen van 0,1; toetsen [ en ]; de knoppen *1x* en *-1x* eronder spelen direct vooruit of achteruit op normale snelheid, ongeacht de huidige richting), achteruit afspelen met knop ◀ of Shift+spatie, herhalen en *Afspelen > Ga naar tijd/frame* (Ctrl+G). Elk kader krijgt een eigen nummer (maskers *M1*, *M2*, ...), ook in de lijst; met *Namen bij de kaders tonen* uit blijft alleen het nummer over, zodat lange namen het beeld niet bedekken. Een naam wijzig je door te dubbelklikken op het label in het beeld of op de naam in de tijdlijn (of in de lijst). De rechter muisknop op een kader of masker opent een menu (naam wijzigen, blur aan/uit, volgen, verwijderen); slepen met rechts verschuift het beeld. Onder de afspeelbalk staat de **tijdlijn** zodra er een analyse is: een baan per persoon, kenteken of voertuig met de stukken waarin die in beeld is (kleur per soort). De streep loopt mee met het afspelen; klik of sleep in de balken om naar dat moment te springen (dat kiest ook die baan), klik op een naam om te kiezen. Ctrl+D heft een keuze van personen op. Het gekozen masker verplaats je door het in het beeld te slepen (dat maakt een sleutelframe op dat frame). Het geluid van een video gaat ongewijzigd mee in de export. *Object selecteren en volgen* (onder de maskerlijst) doet dat in één keer: trek een kader om een persoon of voorwerp, ook iets wat de analyse mist, en Cloaky blurt het en volgt het vanaf dit frame automatisch. *Volg automatisch* laat een bestaand masker vanaf het huidige frame meebewegen met wat eronder zit (handig voor iets wat de analyse mist). *Bestand > Project opslaan* (Ctrl+S) bewaart analyse, namen, keuzes en maskers van alle camera's in een `.cloaky`-bestand; *Project openen* haalt ze terug (de video's moeten op dezelfde plek staan).
6. *Bewerken > Ongedaan maken* (Ctrl+Z) en *Opnieuw* (Ctrl+Y) gelden voor maskers, namen en blurkeuzes. Ctrl+Pijl links/rechts springt naar de vorige of volgende gebeurtenis (iemand komt in beeld of gaat weg, een masker begint of eindigt). *Vanaf hier / Tot hier* onder *Video analyseren* beperkt de analyse tot een stuk; *Blurkracht* kiest fijn, normaal, sterk of zwart afdekken. Cloaky herkent iemand die tot 30 seconden later met bijna dezelfde kleding terugkomt en geeft hem hetzelfde id (alleen het id wordt gedeeld, er wordt tussendoor niets geblurd). Voor het exporteren waarschuwt Cloaky voor heel korte of onzekere sporen, en naast elke export komt een rapport (`.txt`). *Bestand > Batch* verwerkt meerdere video's achter elkaar.
7. Onder *Ook zoeken en blurren* kies je per soort of die gezocht en geblurd wordt: kentekens (standaard aan), fietsen, brommers en motoren, auto's, vrachtwagens en bussen. Elke soort staat in de lijst met eigen nummering (*Fiets 1*, *Auto 2*, *Kenteken 3*); je kunt ze een naam geven of uitzetten zoals een persoon. Een soort die je pas na de analyse aanvinkt wordt gevonden bij een nieuwe analyse; uitvinken werkt direct. Een fietser blijft een persoon: de fiets en de berijder blur je apart.
8. *Geblurde video exporteren*. Het origineel blijft onaangeroerd. Cloaky gebruikt hardware-encoding als die er is (Intel QSV, Nvidia NVENC of AMD AMF) en anders libx264. Een lopende analyse of export stop je met *Annuleren* of Esc.

### Sense-exports (TKH/VDG)

Kies bij *Sense-export openen* de **hele exportmap** (de map met `Program` en `Data`). Heeft de export meer camera's, dan staan ze in het zijpaneel onder *Camera*: analyseer en corrigeer ze één voor één (✓ = geanalyseerd). De beelden van een camera staan in `Data\Export_…\Store\DivaStore_NNN\<datum>\DVR….Video.data`; Cloaky leest alle fragmenten van die camera achter elkaar.

Bij *Exporteren* worden alle geanalyseerde camera's in één keer geblurd; de uitvoer is weer een complete Sense-export (nieuwe map `…_geblurd`, met de meegeleverde SensePlayer), met dezelfde tijdstempels. Camera's zonder analyse of maskers worden ongewijzigd meegekopieerd (Cloaky vraagt dat eerst). Pauzes in de opname (tijdsprongen) blijven in de uitvoer bestaan, maar tellen in het voorbeeld niet mee.

## Webversie (zonder installatie)

Cloaky draait ook als webapplicatie, voor een Linux-server, een container of een pc waar geen
installatie is toegestaan: `pip install ".[web]"` en `cloaky-web`, of de meegeleverde Dockerfile.
De bediening gaat via de browser en heeft dezelfde opties als de app (Sense-exports, maskers met
sleutelframes en volgen, ongedaan maken, tijdlijn, batch, projecten), met dezelfde kern, volledig offline en
standaard alleen bereikbaar op de eigen pc met een geheim token. Op Windows is er ook een draagbare zip (`Cloaky-web-….zip` bij de release): uitpakken en
`CloakyWeb.exe` starten, zonder Python of beheerder. Zie [docs/webversie.md](docs/webversie.md)
voor het gebruik en de beveiliging.

## Systeemeisen

Cloaky draait volledig offline en kiest zelf de snelste hardware die de pc heeft: het meet bij de eerste analyse de CPU, elke Intel-GPU en een eventuele Intel-NPU, en gebruikt het snelste apparaat (of de snelste combinatie). Een ontbrekend of defect apparaat valt vanzelf af; de CPU werkt altijd.

| | Minimaal | Aanbevolen |
|---|---|---|
| Windows | Windows 10 (1809 of nieuwer) of 11, 64-bit | Windows 11 |
| Processor | 64-bit Intel of AMD met SSE4.2 (eis van OpenVINO); 4 kernen | Intel Core 8e generatie of nieuwer, 4 kernen of meer |
| Geheugen | 4 GB voor video tot 4K; 8K vraagt 8 GB | 8 GB of meer |
| Schijfruimte | Setup 141 MB; ruimte voor de geblurde video (ongeveer zo groot als het origineel) plus 1 GB marge | SSD |
| Videokaart | Niet nodig | Intel-iGPU/Arc met bijgewerkte Intel-grafisch stuurprogramma; een Intel-NPU (Windows 11 22H2 of nieuwer) wordt ook gebruikt |
| Internet | Niet nodig, nergens | |

Gemeten, op een Intel i5-8265U (4 kernen, UHD 620, 8 GB), video 2560x1920 (zie [docs/metingen.md](docs/metingen.md)): analyseren 10-12 fps op de iGPU (7,5 fps alleen CPU), exporteren 22-28 fps, piekgeheugen ongeveer 1 GB bij analyseren en 0,7 GB bij exporteren. Een 8K-export (7680x4320) piekt op ongeveer 3,4 tot 3,9 GB: daarom het advies van 8 GB. Een snellere CPU of iGPU is evenredig sneller.

Niet gemeten (geen hardware beschikbaar): Nvidia- en AMD-videokaarten (hun hardware-encoders NVENC en AMF worden geprobeerd en vallen anders terug), een Intel-NPU, en pc's zonder AVX2. De eisen voor processor en Windows-versie komen uit de documentatie van OpenVINO en Qt, niet uit eigen metingen op die pc's. Een TPU (zoals Google Coral) wordt niet ondersteund.

Bronnen: MP4, M4V, MKV, AVI, MOV en Sense-exports (TKH/VDG, H.264). Tot 8K is bedoeld; H.265 in een Sense-export en HEVC-export boven 4K zijn nog niet met echte opnames getest.

## Ontwikkelen

Vereist: Python 3.12 op Windows 11 of macOS (Apple Silicon; daar `python3.12 -m venv .venv && source .venv/bin/activate`).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install          # controles bij elke commit
python -m cloaky            # app starten
```

Installer lokaal bouwen (vereist [Inno Setup](https://jrsoftware.org/isinfo.php)):

```powershell
pip install ".[bouw]"
pyinstaller --noconfirm packaging/cloaky.spec
iscc /DVersie=1.0.0 packaging\cloaky.iss   # resultaat: dist\Cloaky-1.0.0-setup.exe (versie naar keuze)
```

De macOS-dmg bouw je op een Mac met `pip install ".[bouw]"` en `packaging/macos/bouw.sh` (resultaat: `dist/Cloaky-<versie>-macos-arm64.dmg`).

### Een taal toevoegen

1. Kopieer `cloaky/talen/nl.json` naar `cloaky/talen/<code>.json` (bv. `es.json`) en vertaal de waarden; zet bij `_naam` de taal in zijn eigen woorden. Laat de `{plaatshouders}` staan. Een ontbrekende sleutel valt terug op het Nederlands.
2. Voeg in `packaging/cloaky.iss` een regel toe bij `[Languages]` (met dezelfde code) en een regel `<code>.ExeVast=…` bij `[CustomMessages]`.

Het taalmenu en de taalkeuze pikken het bestand vanzelf op; `tests/test_taal.py` controleert dat de sleutels en plaatshouders kloppen.

Bij elke commit en in CI draaien dezelfde controles: `ruff` (lint en opmaak), `mypy` (types), `vulture` (dode code) en `pytest`.

## Prestaties meten

`Cloaky.exe --meet video.mp4` (of `python -m cloaky --meet video.mp4`) meet per stap (openen,
decoderen, analyseren, bewaren, exporteren) tijd, cpu-belasting en piekgeheugen op jouw pc; de
uitkomst staat in `%LOCALAPPDATA%\Cloaky\meting.json`. Zie [docs/metingen.md](docs/metingen.md).

## Projectstructuur

```text
cloaky/
  kern/      # video, modellen, tracking en blur; kent geen Qt
  gui/       # PySide6-interface en thema.qss; roept alleen de kern aan
  web/       # webversie: Starlette-server en browserpagina (static/); roept alleen de kern aan
  talen/     # alle UI-teksten, één JSON-bestand per taal (nl, en, de, fr)
  taal.py    # taalkeuze en laden van de teksten; teksten.py geeft er toegang toe
tests/       # pytest, spiegelt de pakketstructuur
docs/        # metingen en achtergrond
packaging/   # PyInstaller-spec en Inno Setup-script voor de Windows-installer
gereedschap/ # hulpscripts voor ontwikkelaars (modellen exporteren)
```

## Modellen

Cloaky gebruikt [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/)-pose voor personen en hoofdposities, geëxporteerd naar OpenVINO, het MIT-gelicentieerde [open-image-models](https://github.com/ankandrew/open-image-models) (YOLOv9-t) voor kentekens, het COCO-model YOLO26n voor fietsen, motoren, auto's en vrachtwagens, [VitTrack](https://github.com/opencv/opencv_zoo/tree/main/models/object_tracking_vittrack) (Apache-2.0, OpenCV Zoo) voor het volgen van een handmatig masker, naast een eenvoudige kleurvergelijking (zonder model) om iemand die terugkomt te herkennen. De modellen staan als OpenVINO-bestanden in `cloaky/modellen` en gaan met de installer mee. `gereedschap/exporteer_vittrack.py` zet VitTrack om naar OpenVINO. Het volgen van een masker meet CPU en iedere GPU en kiest het apparaat met de laagste wachttijd per frame; het decoderen loopt daarnaast op een eigen thread. `gereedschap/exporteer_model.py` maakt de YOLO-modellen opnieuw uit de Ultralytics-gewichten (alleen voor ontwikkelaars); het kentekenmodel is het MIT-model naar OpenVINO omgezet. De CPU rekent altijd in f32, de iGPU in f16.

## Releases

Een PR die het versienummer in `pyproject.toml` verhoogt, levert na de merge automatisch een release op met de setup.exe. De workflow bouwt de installer op Windows, installeert hem, draait `Cloaky.exe --zelftest` en verwijdert hem weer voordat de release verschijnt.

## Licentie

Cloaky is vrije software onder de [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). De YOLO-modellen van Ultralytics vallen onder dezelfde licentie.
