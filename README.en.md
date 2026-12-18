# Cloaky

*[Nederlandse versie](README.md)*

Cloaky is an app for Windows 11 and macOS (Apple Silicon) that makes faces or whole people in recorded camera footage unrecognisable. You choose who is blurred; Cloaky follows those people across all frames and exports a new video. The original is never touched.

> **Status:** working and under development. Cloaky opens videos and Sense exports, finds and tracks people, licence plates and vehicles, lets you choose what is blurred (including manual masks), shows a timeline and exports a blurred video (with sound) or a complete blurred Sense export. Not yet tested with real recordings: H.265 in Sense exports, HEVC export above 4K and sound in Sense exports.

## Installing

Download `Cloaky-<version>-setup.exe` from the [latest release](https://github.com/Sarnog/cloaky/releases) and run it. The setup contains everything (Python, Qt, OpenVINO, FFmpeg) and works without internet; Python does not need to be installed. By default Cloaky installs for the current user only, without administrator rights. Uninstall via *Settings > Apps*.

### macOS (Apple Silicon)

Download `Cloaky-<version>-macos-arm64.dmg` from the release, open it and drag Cloaky to *Applications*. It also contains everything and works without internet. Intel Macs are not supported: OpenVINO 2026 no longer ships a version for them. Analysis runs on the CPU of the Apple chip (OpenVINO has no GPU there); export uses the chip's video encoder (VideoToolbox) and otherwise libx264.

The app is not notarized (that needs a paid Apple developer account), so on first launch macOS says the app is unverified. Open it with right-click > *Open* > *Open*, or via *System Settings > Privacy & Security > Open Anyway*. This is needed only once. Data (model cache, log, remembered analyses) lives in `~/Library/Application Support/Cloaky`.

## Languages

Cloaky comes in Dutch, English, German and French. The setup asks for a language and that becomes the language of the app; without a choice Cloaky follows the Windows or macOS language and falls back to Dutch. You can change it at any time via *View > Language* (applies after a restart). The report that accompanies an export is written in the chosen language too.

*Help > About Cloaky* shows the loaded components, the compute devices found (CPU and iGPU) and the device and speed (frames per second) of the last analysis. At start-up Cloaky measures iGPU, CPU and both together (the tiles of an image are then divided over both) and picks the fastest. If there are more Intel GPUs (for example iGPU and Arc), all are measured and also used together. To use a fixed device, choose it in the side panel under *Compute device*. Nvidia and AMD cards are not used for detection (OpenVINO only supports Intel), but are used for exporting (NVENC and AMF, if present). With *Detection > Automatic* it only detects as often as the PC keeps up with and tracks people in between, so even an older laptop (for example 8th generation i5) can cope.

## Privacy (GDPR)

- **Fully offline.** No network traffic, no telemetry, no updates or model downloads during use.
- **No footage leaves the machine.** Everything runs on your own PC; the models come with the installer. Cloaky only stores the model cache, the chosen compute setup and measurements in `%LOCALAPPDATA%\Cloaky` (macOS: `~/Library/Application Support/Cloaky`), never footage.
- **No camera footage in this repo.** `.gitignore` and a pre-commit check keep out videos, Sense exports and project data.

## Usage

1. *File > Open video* (MP4, M4V, MKV, AVI, MOV), or *File > Open Sense export* (see below).
2. Choose the *Detection model* (Fast, Mixed or Accurate) and *Analyse video*: Cloaky finds the people and tracks them. *Mixed* uses the small model everywhere and the large model where there is movement or a person.
3. Under *Blur*, choose what happens to everyone by default (whole people, faces only or no blur). You can deviate per person in the list, or in the image: click a person or draw a box to select several (Ctrl or Shift adds), and double-click or press B to switch their blur mode. With *Invert* the background is blurred too: set the people who must stay visible to *Do not blur*.
4. Did the model miss something (for example someone far away)? Draw a **mask**: *New mask* (ellipse, rectangle or polygon) and drag or click in the image. Go to another frame and choose *Keyframe here* to redraw the shape: in between, the mask moves along. *Starts here* and *Ends here* limit the mask. *Help > Shortcuts and controls* (F1) shows all shortcuts and mouse controls. Scrolling zooms, the right mouse button pans (View menu: Ctrl+=, Ctrl+- and Ctrl+0). *Select and track object* does it in one go: draw a box around a person or object, even something the analysis misses, and Cloaky blurs it and tracks it automatically from this frame. *Track automatically* lets an existing mask follow what is beneath it from the current frame.
5. Below the image is the playback bar (start/end, 10 seconds and 1 frame back or forward, speed slider up to 16x, reverse playback, loop and *Playback > Go to time/frame*, Ctrl+G). Every box has its own number (masks *M1*, *M2*, ...); with *Show names at the boxes* off only the number remains. Rename by double-clicking the label in the image or the name in the timeline; the right mouse button on a box or mask opens a menu. Once there is an analysis, the **timeline** shows a lane per person, licence plate or vehicle with the stretches in which it is in view. Sound is carried over unchanged in the export. *File > Save project* (Ctrl+S) stores analysis, names, choices and masks of all cameras in a `.cloaky` file; *Open project* restores them (the videos must be in the same place).
6. *Edit > Undo* (Ctrl+Z) and *Redo* (Ctrl+Y) apply to masks, names and blur choices. Ctrl+Left/Right jumps to the previous or next event. *From here / Up to here* limits the analysis to a part; *Blur strength* chooses fine, normal, strong or black cover. Cloaky recognises someone who returns within 30 seconds in nearly the same clothing and gives them the same id (only the id is shared; nothing in between is blurred). Before exporting, Cloaky warns about very short or uncertain tracks, and a report (`.txt`) is written next to every export. *File > Batch* processes several videos in a row.
7. Under *Also search and blur* you choose per kind whether it is searched and blurred: licence plates (on by default), bicycles, mopeds and motorcycles, cars, lorries and buses. A cyclist remains a person: the bicycle and the rider are blurred separately.
8. *Export blurred video*. The original is never touched. Cloaky uses hardware encoding if available (Intel QSV, Nvidia NVENC or AMD AMF) and otherwise libx264. Stop a running analysis or export with *Cancel* or Esc.

### Sense exports (TKH/VDG)

With *Open Sense export*, choose the **whole export folder** (the folder with `Program` and `Data`). If the export has several cameras, they appear in the side panel under *Camera*: analyse and correct them one by one (✓ = analysed). When exporting, all analysed cameras are blurred at once; the output is again a complete Sense export (new folder `…_blurred`, with the bundled SensePlayer), with the same timestamps. Cameras without analysis or masks are copied unchanged (Cloaky asks first).

## Web version (no installation)

Cloaky also runs as a web application, for a Linux server, a container or a PC where installing
is not allowed: `pip install ".[web]"` and `cloaky-web`, or the supplied Dockerfile. It has the same
options as the app (Sense exports, masks with keyframes and tracking, undo, timeline, batch,
projects), uses the same core, runs fully offline and by default is only reachable from the PC
itself with a secret token. On Windows there is also a portable zip (`Cloaky-web-….zip` with the
release): unpack it and start `CloakyWeb.exe`, no Python or administrator needed. See
[docs/webversie.md](docs/webversie.md) (Dutch) for usage and security.

## System requirements

| | Minimum | Recommended |
|---|---|---|
| Windows | Windows 10 (1809 or newer) or 11, 64-bit | Windows 11 |
| Processor | 64-bit Intel or AMD with SSE4.2 (OpenVINO requirement); 4 cores | Intel Core 8th generation or newer, 4 cores or more |
| Memory | 4 GB for video up to 4K; 8K needs 8 GB | 8 GB or more |
| Disk space | Setup 141 MB; room for the blurred video (about as large as the original) plus 1 GB spare | SSD |
| Graphics | Not needed | Intel iGPU/Arc with an up-to-date Intel graphics driver; an Intel NPU (Windows 11 22H2 or newer) is also used |
| Internet | Not needed, anywhere | |

Measured on an Intel i5-8265U (4 cores, UHD 620, 8 GB), video 2560x1920 (see [docs/metingen.md](docs/metingen.md), in Dutch): analysing 10-12 fps on the iGPU (7.5 fps CPU only), exporting 22-28 fps, peak memory about 1 GB when analysing and 0.7 GB when exporting. An 8K export (7680x4320) peaks at about 3.4 to 3.9 GB, hence the 8 GB advice.

Sources: MP4, M4V, MKV, AVI, MOV and Sense exports (TKH/VDG, H.264). Up to 8K is intended.

## Development

Requires Python 3.12 on Windows 11 or macOS (Apple Silicon).

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install          # checks on every commit
python -m cloaky            # start the app
```

Build the installer locally (requires [Inno Setup](https://jrsoftware.org/isinfo.php)):

```powershell
pip install ".[bouw]"
pyinstaller --noconfirm packaging/cloaky.spec
iscc /DVersie=1.0.0 packaging\cloaky.iss   # result: dist\Cloaky-1.0.0-setup.exe
```

The same checks run on every commit and in CI: `ruff` (lint and format), `mypy` (types), `vulture` (dead code) and `pytest`.

### Adding a language

1. Copy `cloaky/talen/nl.json` to `cloaky/talen/<code>.json` (for example `es.json`) and translate the values; set `_naam` to the language in its own words. Keep the `{placeholders}`. A missing key falls back to Dutch.
2. In `packaging/cloaky.iss` add a line under `[Languages]` (same code) and a `<code>.ExeVast=…` line under `[CustomMessages]`.

The language menu and language choice pick the file up automatically; `tests/test_taal.py` checks that keys and placeholders match.

## Licence

Cloaky is free software under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). The Ultralytics YOLO models fall under the same licence.
