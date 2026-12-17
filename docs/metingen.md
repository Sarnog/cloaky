# Metingen

Alles in Cloaky dat met hardware te maken heeft, is gemeten en niet aangenomen. De meting is
herhaalbaar: `Cloaky.exe --meet video.mp4 [aantal beelden]` (of `python -m cloaky --meet ...`)
draait elke verwerkingsstap in een eigen proces en schrijft tijd, cpu-belasting en piekgeheugen naar
`%LOCALAPPDATA%\Cloaky\meting.json`. De gpu-belasting staat er niet in: lees die tijdens de meting
af in Taakbeheer (tabblad Prestaties). Een stap die op de pc niet kan (geen iGPU, geen
hardware-decoder of -encoder) staat als fout in het rapport.

De cpu-belasting is het gemiddelde over alle kernen (100% = elke kern de hele tijd bezig).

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
