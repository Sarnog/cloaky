# Cloaky als webapplicatie

De webversie draait Cloaky als een kleine server en wordt bediend in de browser. Zo kan Cloaky op
een Linux-server, in een container of op een pc met Python draaien, zonder dat iemand een
programma hoeft te installeren (`pip install` in een eigen omgeving heeft geen beheerdersrechten
nodig). Een draagbare Windows-map zonder Python, die je alleen hoeft uit te pakken, volgt als
aparte stap; die is nog niet gebouwd. Alles blijft offline: de pagina laadt niets van buiten (geen CDN, geen lettertypen, geen
statistieken) en er gaat geen beeld naar derden (AVG).

## Waarom een lokale server met een webpagina

| Optie | Oordeel |
|---|---|
| **Python-server + webpagina (gekozen)** | Hergebruikt `kern/` (analyse, tracking, blur, export) ongewijzigd; de pagina is dunne bediening. Draait overal waar Python en OpenVINO draaien. |
| Qt voor WebAssembly | De hele GUI zou in de browser draaien, maar OpenVINO, FFmpeg en grote video's kunnen daar niet: de analyse moet dus alsnog op een server, en grote bestanden door de browser. Veel werk voor een slechter resultaat. |
| Het bestaande venster delen (VNC/RDP) | Geen echte webapp, onbruikbaar voor meer dan een gebruiker, beeld en bediening lopen traag. |

De webversie kopieert geen logica uit de GUI: `web/video.py` bouwt de `Blurkeuze` uit dezelfde
instellingen en gebruikt dezelfde `analyseer`, `exporteer`, `blur_frame`, `controleer` en
`maak_rapport` als de app. Het projectformaat en het automatisch onthouden van analyses
(`kern/geheugen.py`) zijn gedeeld: een video die je al eerder analyseerde, komt met zijn
analyse, keuzes en maskers terug.

## Starten

**Zonder Python, zonder beheerder (Windows):** download bij een release `Cloaky-web-<versie>-windows-x64.zip`,
pak hem uit en dubbelklik `CloakyWeb.exe`. De link met het token staat in het zwarte venster en
opent in de browser; sluit het venster om te stoppen. Alle opties hieronder werken ook als
`CloakyWeb.exe --poort 9000`.

**Met Python (Linux, macOS, Windows):**

```bash
pip install ".[web]"             # alleen de kern en de webversie, zonder Qt
cloaky-web                       # of: python -m cloaky.web
```

Cloaky toont een link met een geheim token en opent hem (alleen op de eigen pc) in de browser. De
server luistert standaard **alleen op 127.0.0.1**. Opties:

| Optie | Betekenis |
|---|---|
| `--host 0.0.0.0` | Ook vanaf andere pc's bereikbaar (zie *Beveiliging*) |
| `--poort 8080` | Poort |
| `--data MAP` | Waar `invoer/` en `uitvoer/` staan (standaard `%LOCALAPPDATA%\Cloaky\web` of `~/.cache/Cloaky/web`) |
| `--tls-cert`, `--tls-sleutel` | https zonder aparte proxy |
| `--geen-browser` | De pagina niet zelf openen |

Omgevingsvariabele `CLOAKY_TOKEN` kiest een vast token (handig in een container); anders komt er
bij elke start een nieuw.

Container (de Dockerfile in de repo):

```bash
docker build -t cloaky-web .
docker run -p 8080:8080 -v cloaky-data:/data -e CLOAKY_TOKEN=kies-iets-geheims cloaky-web
```

Een Intel-iGPU in de container vraagt `--device /dev/dri` en de Intel-compute-runtime in het
image; zonder dat rekent Cloaky op de CPU.

## Gebruik

De webversie heeft dezelfde opties als de Windows-app.

1. **Video uploaden** of **Sense-export uploaden (map)**: kies de hele exportmap (met `Program` en
   `Data`); de browser stuurt de bestanden één voor één. Of zet een bestand of map zelf in `invoer/`
   op de server (voor hele grote bestanden sneller dan uploaden). Kies *Openen*. Heeft een
   Sense-export meer camera's, dan kies je ze bij *Camera* (✓ = er is werk aan).
2. *Video analyseren*: kies model, detectie-interval, rekenapparaat en de extra soorten. *Vanaf hier*
   en *Tot hier* beperken de analyse tot een stuk (de rest blijft zoals het was). *Annuleren* stopt
   direct. *Alle video's blurren* doet alle video's uit de lijst achter elkaar met de algemene keuzes.
3. Kies onder *Blurren* wat er standaard gebeurt, de blurkracht en of de achtergrond omgekeerd
   wordt. Per persoon kun je een eigen modus en naam geven; met ⇄ zet je de blur van die persoon
   vanaf het huidige frame om. Klik of trek een kader in het beeld om personen te kiezen (Ctrl of
   Shift voegt toe); `B` wisselt de blurmodus van de keuze.
4. *Voorbeeld met blur* toont het resultaat. Spatie speelt af, de snelheidsschuif gaat van 0,1x tot
   16x en achteruit, `[` en `]` passen de snelheid aan, pijltoetsen stappen (Shift: 10 frames). De
   tijdlijn toont wie wanneer in beeld is; ⏮ ⏭ springen naar de vorige of volgende gebeurtenis.
   Het scrollwiel zoomt, met de rechter- of middelste muisknop verschuif je het beeld.
5. Mist het model iets: teken een masker (*Rechthoek*, *Ellips* of *Veelhoek*; bij een veelhoek klik
   je de hoekpunten en sluit een dubbelklik of Enter de vorm). Kies een masker en sleep het of zijn
   hoekpunten: op een ander frame wordt dat een sleutelframe en beweegt het masker ertussen mee.
   *Begint hier* en *Eindigt hier* zetten het bereik, *Volg automatisch* laat het masker meebewegen
   met wat eronder zit, *Object kiezen en volgen* doet beide in één keer.
6. Ongedaan maken en opnieuw (Ctrl+Z, Ctrl+Y) gelden per camera, tot 100 stappen.
7. *Geblurde video exporteren*. Cloaky waarschuwt eerst voor korte, onzekere en ongeblurde sporen
   en voor camera's zonder analyse. De uitvoer (met rapport) komt in de lijst *Uitvoer*; een
   Sense-export komt als complete nieuwe map en wordt als zip gedownload.
8. *Project downloaden (.cloaky)* en *Project openen* bewaren en herstellen de analyse, keuzes en
   maskers van deze video (het werk wordt ook vanzelf onthouden). *Over* toont de versies en
   rekenapparaten, *Sneltoetsen* de toetsen, en *Uiterlijk* kiest licht of donker.

## Beveiliging

- **Token verplicht, ook op localhost.** Zonder token geeft elke URL 401. De link met `?token=`
  zet een cookie (`HttpOnly`, `SameSite=Strict`) en stuurt door naar een schone URL; scripts sturen
  `Authorization: Bearer <token>`. Het token wordt in constante tijd vergeleken.
- **Standaard alleen op de eigen pc bereikbaar.** Voor andere pc's: `--host 0.0.0.0`, en dan
  https (`--tls-cert`, of een omgekeerde proxy zoals Caddy of nginx), want zonder https reist het
  token onversleuteld over het netwerk. Cloaky waarschuwt hiervoor bij het starten.
- **Namen van uploads zijn streng gecontroleerd**: geen mappen, geen verborgen bestanden, alleen
  videotypen. Een bestaande naam wordt nooit overschreven en een afgebroken upload laat niets
  achter. De server houdt 512 MB schijfruimte vrij.
- **Geen telemetrie.** OpenVINO's telemetrie (bij pip-installaties een afhankelijkheid) staat uit
  voordat het geladen wordt; de pagina maakt geen externe verbindingen.

## Grenzen

- **Eén gedeelde werkruimte**: wie het token heeft, werkt in dezelfde video en taak, en er loopt
  hooguit één analyse of export tegelijk (de hardware is daar ook op berekend). Geen
  gebruikersaccounts.
- Een projectbestand hoort bij dezelfde video (zelfde aantal camera's); de paden in een project
  van de Windows-app worden niet gebruikt, het werk komt op de geopende video.
- De pagina volgt het taalsysteem van de app: alle teksten staan in `cloaky/talen/<code>.json`
  (de webteksten onder `WEB`), en een taal toevoegen werkt vanzelf ook voor de webversie. De
  bezoeker kiest de taal bovenin (bewaard in de browser); de server stuurt fouten als sleutel en
  de pagina vertaalt ze. Alleen de startmelding en het rapport bij een export volgen de taal
  van de server.
- Het voorbeeld past de blur toe op het volledige frame voor het verkleind wordt; bij 8K is een
  frame ophalen daardoor merkbaar trager dan bij Full HD.

## Wat getest is

Getest: de API en beveiliging met pytest (zonder Qt, ook Sense-upload en -export met een
nagemaakte export), de hele keten (uploaden, openen, analyseren met het echte model, maskers
tekenen en slepen, ongedaan maken, selecteren, achteruit afspelen, exporteren) in Chromium met een
video van de doelcamera, een schone omgeving zonder PySide6, en de uitvoerbare bundel van
`CloakyWeb` op Linux (zelftest en server). De Windows-zip wordt in de CI uitgepakt, gezelftest en
gestart.

**Niet getest**: een echte Sense-export met H.265 of 8K (alleen H.264 bekend), de Dockerfile (geen Docker-daemon beschikbaar bij het bouwen), Intel-iGPU op
Linux of in een container, Windows en macOS als server, Firefox en Safari, uploads van meerdere
gigabytes, video's boven Full HD, en meerdere gebruikers tegelijk.
