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
