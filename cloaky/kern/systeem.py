"""Versies en rekenapparaten van OpenVINO en FFmpeg, voor het Over-venster en de zelftest."""

import tempfile
import traceback
from contextlib import suppress
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import openvino as ov

from cloaky import teksten
from cloaky.kern.detector import (
    MODEL_KENTEKEN,
    MODEL_NAUWKEURIG,
    MODEL_SNEL,
    MODEL_VOERTUIG,
    Detector,
    apparaat_keuze,
)
from cloaky.kern.objectvolger import volgmodel


@dataclass(frozen=True)
class Systeeminfo:
    openvino: str
    apparaten: tuple[str, ...]
    ffmpeg: str


def beschrijving(core: ov.Core, apparaat: str) -> str:
    """Volledige naam, bv. "GPU: Intel(R) UHD Graphics 620 (iGPU), 3.9 GB geheugen".

    Bij een GPU staat erbij hoeveel geheugen die kan gebruiken: eigen geheugen (VRAM) van een
    losse videokaart, of bij een iGPU het deel van het werkgeheugen dat hij mag delen.
    """
    tekst = f"{apparaat}: {core.get_property(apparaat, 'FULL_DEVICE_NAME')}"
    if apparaat.startswith("GPU"):
        with suppress(RuntimeError, ValueError):
            tekst += f", {core.get_property(apparaat, 'GPU_DEVICE_TOTAL_MEM_SIZE') / 2**30:.1f} GB"
    return tekst


def systeeminfo() -> Systeeminfo:
    """Laadt OpenVINO en FFmpeg echt in, zodat een onvolledige installatie hier meteen opvalt.

    Geeft een RuntimeError als OpenVINO de CPU niet vindt: zonder CPU-plugin kan Cloaky niets
    analyseren, en een lege lijst zou dat verbergen.
    """
    core = ov.Core()
    apparaten = tuple(beschrijving(core, a) for a in core.available_devices)
    if not any(a.startswith("CPU") for a in apparaten):
        raise RuntimeError(teksten.FOUT_GEEN_CPU)
    # get_version() geeft "2026.5.0-23836-…"; alleen het versienummer is relevant
    return Systeeminfo(str(ov.get_version()).split("-")[0], apparaten, av.ffmpeg_version_info)


ZELFTEST_LOG = "cloaky-zelftest.log"


def draai_zelftest() -> int:
    """De zelftest als exitcode (0 = goed). De app en de webversie hebben geen console die CI kan
    lezen, dus een fout gaat met zijn oorzaak naar een logbestand."""
    try:
        zelftest()
    except Exception:
        Path(tempfile.gettempdir(), ZELFTEST_LOG).write_text(traceback.format_exc())
        return 1
    return 0


def zelftest() -> None:
    """Voor de installer-build: laadt alle onderdelen en draait het model op een leeg beeld."""
    systeeminfo()
    for model in (MODEL_SNEL, MODEL_NAUWKEURIG, MODEL_KENTEKEN, MODEL_VOERTUIG):
        Detector(model).detecteer(np.zeros((480, 640, 3), np.uint8))
    # Het volgmodel van handmatige maskers compileert op elk apparaat
    volgmodel(apparaat_keuze())
    # Het terugschrijven van een Sense-export heeft libx264 nodig
    context = av.CodecContext.create("libx264", "w")
    context.width, context.height, context.pix_fmt = 64, 64, "yuv420p"
    context.framerate, context.time_base = Fraction(25), Fraction(1, 25)
    context.open()
