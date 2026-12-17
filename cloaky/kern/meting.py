"""Herhaalbare meting per verwerkingsstap: tijd, cpu-belasting en piekgeheugen.

Aanroepen: `Cloaky.exe --meet video.mp4 [frames]` (of `python -m cloaky --meet ...`). Elke stap
draait in een eigen proces, zodat het piekgeheugen per stap klopt. Een stap die op deze pc niet kan
(geen iGPU, encoder of hardware-decoder ontbreekt) staat als fout in het rapport; er wordt niets
verzonnen. De gpu-belasting meet dit niet: lees die tijdens de meting af in Taakbeheer.
Het rapport komt op het scherm en in `meting.json` in de datamap van Cloaky.
"""

import json
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from functools import partial
from pathlib import Path

import av

from cloaky.kern import hardware
from cloaky.kern.analyse import Analyse, analyseer
from cloaky.kern.blur import Blurkeuze
from cloaky.kern.bron import Videobron, naar_beeld
from cloaky.kern.detector import Detector
from cloaky.kern.logboek import datamap
from cloaky.kern.project import Project, Werk, bewaar, laad
from cloaky.kern.systeem import systeeminfo

STAP_VLAG = "--meet-stap"
# Zoveel beelden uit de video worden gemeten: genoeg voor een stabiel tempo, kort genoeg voor snel
STANDAARD_FRAMES = 200
Stap = Callable[[Path], str]


def _knip(pad: Path, frames: int, doel: Path) -> None:
    """Kopieert de eerste `frames` beelden (zonder opnieuw te coderen) naar een kort bestand."""
    with av.open(str(pad)) as bron, av.open(str(doel), "w") as uit:
        invoer = bron.streams.video[0]
        stroom = uit.add_stream_from_template(invoer)
        n = 0
        for pakket in bron.demux(invoer):
            # Beginnen bij een sleutelframe: eerdere beelden zijn niet te decoderen
            if pakket.dts is None or (n == 0 and not pakket.is_keyframe):
                continue
            pakket.stream = stroom
            uit.mux(pakket)
            n += 1
            if n >= frames:
                break


def _decodeer(pad: Path, hw: str | None = None, threads: str = "AUTO") -> str:
    from av.codec.hwaccel import HWAccel

    hwaccel = HWAccel(hw, allow_software_fallback=False) if hw else None
    with av.open(str(pad), hwaccel=hwaccel) as container:
        stroom = container.streams.video[0]
        stroom.thread_type = threads
        aantal = sum(1 for frame in container.decode(stroom) if naar_beeld(frame).size)
    return f"{aantal} beelden"


def _open(pad: Path) -> str:
    with Videobron(pad) as bron:
        return f"{bron.breedte}x{bron.hoogte} @ {bron.fps:.0f} fps"


def _analyse(pad: Path, apparaat: str | None = None) -> Analyse:
    uitkomst = analyseer(pad, Detector(apparaat_keuze=apparaat), None, lambda *_: True)
    if uitkomst is None:
        raise RuntimeError("analyse afgebroken")
    return uitkomst


def _analyseer(pad: Path, apparaat: str | None = None) -> str:
    return _analyse(pad, apparaat).apparaat


def _export(pad: Path, encoder: str | None = None) -> str:
    from cloaky.kern import export

    if encoder:
        # Alleen deze encoder proberen: ontbreekt hij, dan is de stap een fout
        export.ENCODERS = tuple(e for e in export.ENCODERS if e[0] == encoder)
        export.ENCODERS_8K = tuple(e for e in export.ENCODERS_8K if e[0] == encoder)
    with tempfile.TemporaryDirectory() as map_:
        gebruikt = export.exporteer(
            pad, Path(map_) / "uit.mp4", Analyse({}, "-"), Blurkeuze(), lambda *_: True
        )
    return f"encoder {gebruikt}"


def _bewaar_en_laad(pad: Path) -> str:
    analyse = _analyse(pad)
    with tempfile.TemporaryDirectory() as map_:
        doel = Path(map_) / "meting.cloaky"
        tijden = []
        for stap in (
            lambda: bewaar(Project([Werk(pad, "meting", analyse)]), doel),
            lambda: laad(doel),
        ):
            begin = time.perf_counter()
            stap()
            tijden.append(time.perf_counter() - begin)
        return f"bewaren {tijden[0]:.2f}s, laden {tijden[1]:.2f}s, {doel.stat().st_size} B"


# De naam is wat in het rapport staat; de volgorde is de volgorde van de stappen in de app
STAPPEN: dict[str, Stap] = {
    "openen": _open,
    "decoderen software, alle threads": _decodeer,
    "decoderen software, 1 thread": lambda p: _decodeer(p, threads="NONE"),
    "decoderen d3d11va": lambda p: _decodeer(p, "d3d11va"),
    "decoderen cuda": lambda p: _decodeer(p, "cuda"),
    "decoderen qsv": lambda p: _decodeer(p, "qsv"),
    "analyseren automatisch": _analyseer,
    "analyseren alleen CPU": lambda p: _analyseer(p, "CPU"),
    "analyseren alleen GPU": lambda p: _analyseer(p, "GPU"),
    "bewaren en laden": _bewaar_en_laad,
    "exporteren automatisch": _export,
    **{
        f"exporteren {naam}": partial(_export, encoder=naam)
        for naam in ("libx264", "h264_qsv", "h264_nvenc", "h264_amf", "mpeg4")
    },
}


def _meet_stap(naam: str, pad: Path, frames: int) -> dict[str, object]:
    """Voert één stap uit in dit proces en geeft de meting terug."""
    wand, cpu = time.perf_counter(), time.process_time()
    try:
        detail = STAPPEN[naam](pad)
    except Exception as fout:
        return {"stap": naam, "fout": f"{type(fout).__name__}: {fout}"[:200]}
    wand, cpu = time.perf_counter() - wand, time.process_time() - cpu
    return {
        "stap": naam,
        "detail": detail,
        "seconden": round(wand, 2),
        "fps": round(frames / wand, 1),
        # Gemiddeld over alle kernen van de pc: 100% = elke kern de hele tijd bezig
        "cpu_procent": round(100 * cpu / wand / hardware.kernen()),
        "piek_mb": hardware.piek_mb(),
    }


def _stap_in_eigen_proces(naam: str, pad: Path, frames: int) -> dict[str, object]:
    # Bij de geïnstalleerde app is sys.executable Cloaky.exe zelf; vandaar de vlag in plaats van een
    # scriptpad
    opdracht = [sys.executable, *([] if getattr(sys, "frozen", False) else ["-m", "cloaky"])]
    uitvoer = subprocess.run(
        [*opdracht, STAP_VLAG, naam, str(pad), str(frames)],
        capture_output=True,
        text=True,
        check=False,
    )
    regels = uitvoer.stdout.strip().splitlines()
    if regels:
        return dict(json.loads(regels[-1]))
    return {
        "stap": naam,
        "fout": uitvoer.stderr[-200:] or f"afgesloten met code {uitvoer.returncode}",
    }


def meet(video: Path, frames: int = STANDAARD_FRAMES) -> Path:
    """Meet alle stappen op de eerste `frames` beelden van `video`; geeft het rapport terug."""
    info = systeeminfo()
    with tempfile.TemporaryDirectory() as map_:
        kort = Path(map_) / "meting.mp4"
        _knip(video, frames, kort)
        resultaten = [_stap_in_eigen_proces(naam, kort, frames) for naam in STAPPEN]
    rapport = {
        "systeem": {
            "kernen": hardware.kernen(),
            "geheugen_mb": hardware.geheugen_mb(),
            "openvino": info.openvino,
            "apparaten": info.apparaten,
            "ffmpeg": info.ffmpeg,
        },
        "video": video.name,
        "frames": frames,
        "stappen": resultaten,
    }
    doel = datamap() / "meting.json"
    doel.write_text(json.dumps(rapport, indent=1, ensure_ascii=False), encoding="utf-8")
    return doel


def main(argumenten: list[str]) -> int:
    """`--meet video [frames]` meet alles; `--meet-stap naam video frames` is het kindproces."""
    if argumenten[0] == STAP_VLAG:
        naam, pad, frames = argumenten[1], Path(argumenten[2]), int(argumenten[3])
        print(json.dumps(_meet_stap(naam, pad, frames)))
        return 0
    doel = meet(
        Path(argumenten[1]), int(argumenten[2]) if len(argumenten) > 2 else STANDAARD_FRAMES
    )
    print(doel.read_text(encoding="utf-8"))
    return 0
