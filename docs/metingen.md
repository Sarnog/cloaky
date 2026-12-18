# Metingen

Alles in Cloaky dat met hardware te maken heeft, is gemeten en niet aangenomen. De meting is
herhaalbaar: `Cloaky.exe --meet video.mp4 [aantal beelden]` (of `python -m cloaky --meet ...`)
draait elke verwerkingsstap in een eigen proces en schrijft tijd, cpu-belasting en piekgeheugen naar
`%LOCALAPPDATA%\Cloaky\meting.json`. De gpu-belasting staat er niet in: lees die tijdens de meting
af in Taakbeheer (tabblad Prestaties). Een stap die op de pc niet kan (geen iGPU, geen
hardware-decoder of -encoder) staat als fout in het rapport.

De cpu-belasting is het gemiddelde over alle kernen (100% = elke kern de hele tijd bezig).

## Baseline op de laptop, 2026-12-17 (versie 1.14.0)

Intel i5-8265U (4 kernen, 8 threads), 8 GB (tijdens de meting weinig vrij), UHD 620, OpenVINO
2026.5.1, FFmpeg 9.1. Zelfde video (2560x1920, 200 beelden). Gpu-belasting uit Taakbeheer ("3D"-motor,
hele pc).

| Stap | Tempo | CPU Cloaky | GPU gem./piek | CPU pc gem./piek |
|---|---|---|---|---|
| Decoderen software, alle threads | 73 fps | 47% | | |
| Decoderen software, 1 thread | 55 fps | 40% | | |
| Decoderen D3D11VA | 43 fps | 22% | | |
| Decoderen QSV | 40 fps | 25% | | |
| Analyseren automatisch (koos GPU) | 10-12 fps | 23% | 29% / 57% | 52% / 100% |
| Analyseren alleen GPU (31 ms/tegel) | 11,4 fps | 25% | 42% / 86% | 41% / 55% |
| Analyseren alleen CPU (73 ms/tegel) | 7,5 fps | 63% | 6% / 19% | 81% / 100% |
| Exporteren libx264 | 22 fps | 59% | 8% / 9% | 74% / 97% |
| Exporteren mpeg4 (terugval) | 33 fps | 55% | | |

Bevindingen en wat ermee gedaan is:

1. **QSV-encoder werd nooit gebruikt.** `h264_qsv` opent alleen met pixelformaat nv12; Cloaky bood
   yuv420p aan, dus viel hij stil terug op libx264. Met nv12: 22,6 naar 27,7 fps, CPU 59% naar 42%,
   piekgeheugen 711 naar 526 MB (proef op de laptop). **Opgelost in 1.14.0** (pixelformaat per encoder).
   Beeldkwaliteit en bestandsgrootte zijn nog niet vergeleken.
2. **Hardware-decode is hier trager dan software** (43 en 40 tegen 73 fps) en haalt alleen CPU weg
   (22% tegen 47%). De decoder is nooit de bottleneck (analyse haalt 10 fps), dus Cloaky houdt
   software-decode. Heroverwegen bij 4K/8K HEVC, waar software-decode wel knelt: nog niet gemeten.
3. **De iGPU wordt bij analyseren niet vol benut** (gemiddeld 42%): ruimte voor meer gelijktijdig werk
   of een snellere voorbereiding van de tegels (open punt).
4. Piekgeheugen stond altijd op 0 door ontbrekende types bij de Windows-aanroep. **Opgelost.**
5. De Intel-driver schrijft `kernel.errors.txt` in de werkmap van de app (open punt: werkmap op de
   datamap zetten).

## Baseline 2026-12-17 (versie 1.13.x, vóór optimalisaties)

Meetomgeving: cloud-container, 4 vcpu Intel Xeon 2,1 GHz, 16 GB, **geen gpu**, FFmpeg 9.1,
OpenVINO 2026.5.1. Video: 2560x1920, 20 fps, H.264 (eerste 200 beelden van `deurbel_car.mp4`).
Alleen de CPU-stappen zijn hier meetbaar; de gpu-stappen staan open (zie onderaan).

| Stap | Tempo | CPU | Piek |
|---|---|---|---|
| Openen | 2200 fps | 59% | 135 MB |
| Decoderen, alle threads | 237 fps | 58% | 187 MB |
| Decoderen, 1 thread | 134 fps | 30% | 135 MB |
| Analyseren (CPU) | 26-30 fps | 90% | 645 MB |
| Exporteren, libx264 | 43 fps | 73% | 779 MB |
| Exporteren, mpeg4 (terugval) | 91 fps | 70% | 573 MB |
| Bewaren en laden | < 10 ms | | |

Nog niet gemeten (geen hardware in de meetomgeving): hardware-decode (D3D11VA, Nvidia, QSV),
hardware-encode (QSV, NVENC, AMF), analyse op iGPU of dGPU, meerdere gpu's, NPU, geheugendruk bij
8 GB. Die meting moet op echte pc's: draai `--meet` op de laptop en zet de uitkomst hieronder.

## Geheugenbudget (1.14.0)

Probleem (gemeten): een 8K-export (7680x4320, libx264) had een piek van **3,9 GB**, vooral libx264
zelf (2,5 GB bij `rc-lookahead` 10, 2,0 GB bij 5; het aantal threads maakt voor het geheugen niets
uit) en de wachtrijen tussen decoderen, blurren en coderen. Op een pc met 4 tot 8 GB is dat te veel.

Oplossing: `hardware.frames_in_budget` laat de wachtrijen (voor-decodeerbuffer, achteruitbrokken,
klaarstaande frames) en de lookahead van libx264 meekrimpen met het totale en het nu vrije geheugen.
Op een ruime pc blijven alle waarden op hun oude maximum, dus daar verandert niets.

| 8K-export, 40 beelden | Tijd | Piek |
|---|---|---|
| 16 GB-pc (ongewijzigd) | 8,2 s | 3902 MB |
| nagebootste 4 GB-pc, 1,8 GB vrij | 7,8 s | 3402 MB |

De winst is bescheiden (-13%) en kost geen snelheid; de rest is libx264 en de decoder. Verdere
winst vraagt een lichtere encoder bij weinig geheugen (hardware-encoder, zie hardware-metingen).

## NPU en TPU

- **Intel-NPU** (Core Ultra): OpenVINO ziet hem als apparaat `NPU`. Cloaky meet hem nu mee zoals
  elke GPU (los en in de combinatie `AUTO`) en gebruikt hem alleen als hij de snelste is; compileert
  het model niet, dan valt hij af. De plug-in zit in de installer. **Ongemeten**: er was geen NPU
  beschikbaar. De stap "analyseren alleen NPU" in `--meet` toont op zo'n pc de echte snelheid.
- **TPU** (bijvoorbeeld Google Coral): werkt niet met OpenVINO. Het vraagt een eigen runtime
  (TFLite met Edge-TPU-driver), een int8-gekwantiseerd model en een USB- of PCIe-driver; dat past niet
  in een offline installer zonder drivers en is niet in te bouwen zonder zo'n apparaat om te meten.

## Analyse op de laptop, profiel en sweep (1.14.0)

Profiel van de hoofdthread bij analyseren op de iGPU (300 beelden, 18 s, vóór de verbeteringen):
bewegingsdetectie 6,9 s, omzetten naar modelinvoer 3,9 s, wachten op een vrije GPU-opdracht 3,9 s,
verkleinen naar 640 px 1,2 s, kledingverkleining 1,0 s. De iGPU zat gemiddeld op ~42% omdat het
voorwerk op de processor de rem was, niet de grafische chip.

Verbeteringen: de bewegingsdetectie draait nu op een eigen thread (naast het decoderen) en de
omzetting naar RGB/NCHW/0-1 zit in het model zelf (OpenVINO PrePostProcessor). Gemeten op de
laptop: **16,4 naar 20-23 fps** (video zonder personen); de vakken van de oude en nieuwe
voorbewerking zijn vrijwel gelijk (gemiddelde overlap 99%, niets gemist). Export met de
iGPU-encoder 33,9 fps bij 45% CPU en 526 MB piek (was 22 fps, 59%, 711 MB).

Sweep van `NUM_STREAMS` (1 tot 6) en maximaal aantal fijne tegels (3 of 5), vorige versie: 17,0 tot
18,2 fps; 5 tegels is steeds trager; 3 streams met 3 tegels is het snelst (+6% op de nieuwste
versie), maar kost 59% in plaats van 37% CPU. Het werkgeheugen blijft overal ~1,0 GB; de GPU
gebruikt 71 (1 stream) tot 279 MB (6 streams) gedeeld geheugen en geen eigen VRAM. Omdat de winst
klein is en de CPU-belasting flink stijgt, blijft de instelling van OpenVINO (`THROUGHPUT`) staan.

## Gemiste personen, regelvarianten (laptop, v1.14.0)

Detectie op elk beeld als referentie; de 2-beeldengrens bij beweging blijft nodig (een grens van 6
laat op alle video's meer personen onbedekt). Een nieuw spoor mocht alleen starten vanaf zekerheid
0,45; bovenlijven, mensen achter een raam en mensen dicht bij elkaar haalden die niet. Gekozen regel:
**start ook bij minstens 10 goed zichtbare lichaampunten en zekerheid van 0,30** (lampen halen hooguit 8
punten): verbetert Sense-camera 1 met 21% en camera 2 met 15% onbedekte vakken zonder extra valse
vlakken. Sterker (ook `MIN_TREFFERS=1`) geeft -47% en -31%, maar 63% meer vakken en meer geblurde
lampen; niet gekozen. `deurbel_juezmx` blijft deels onbedekt: daar haalt geen detectie de drempels.

Cloaky zelf gebruikt in rust 0% van de iGPU, ook met een video geladen en afspelend (gemeten);
een eerder gezien 94% was een testproces van de meting.

## Besluit: geen 2-beeldengrens bij beweging (1.16.0)

De grens (detectie minstens om de 2 beelden bij beweging) dekte meer, maar maakte de analyse 2-3x trager (deurbel_juezmx 73 -> 170 s). Sarnog kiest snelheid: handmatig nabewerken is acceptabel. De grens is verwijderd; het automatische interval is weer `OVERHEAD` x rekentijd, begrensd op `MAX_INTERVAL`. De spoorstart-regel (>= 10 zichtbare punten en zekerheid >= 0,30) blijft: die zit alleen in de tracker en kost geen modeltijd. Bovenstaande dekkingsmetingen zijn met de grens gedaan en moeten zonder grens opnieuw bevestigd worden.

### Meting laptop op 06adea7 (zonder grens, met startregel)

| Video | gemist | fps | tijd |
|---|---|---|---|
| deurbel_person | 24 van 119 | 17,1 | 7 s |
| Sense cam1 | 113 van 246 | 21,9 | 27 s |
| Sense cam2 | 98 van 195 | 16,2 | 37 s |
| deurbel_juezmx | 66 van 74 (49 van 67 valse vlakken geblurd) | 16,7 | 80 s |

Snelheid ~2,3x boven de variant met grens (7-8 fps). Zonder startregel was het gemist-aantal hoger (Sense cam1 146, cam2 104, juezmx 74).

## Detectie-interval "Automatisch, nauwkeuriger" (1.18.0)

Laptopmeting op deurbel_juezmx, alleen personen: het grotere model (Nauwkeurig) sluit de gaten niet (81/120 beelden met vak in 41-47 s bij elk beeld, gelijk aan Gemengd; auto 18/120 voor beide) en kost fps (12,4 tegen 18,5). Een vaker hele-beeld-ronde helpt weinig (1 s: 24/120 bij 13,1 fps). Het gat zit dus in het detectie-interval van de automatische stand. Daarom een extra keuze in de lijst die het automatische interval op 2 begrenst (trager, vaker detecteren). Kentekens en voertuigen: automatisch even goed gedekt als bij elk beeld (0 gemist, behalve 150 van 20275 automerken op Sense 2).
