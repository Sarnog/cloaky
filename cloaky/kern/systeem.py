"""Versies en rekenapparaten van OpenVINO en FFmpeg, voor het Over-venster en de zelftest."""

from dataclasses import dataclass
from fractions import Fraction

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


def systeeminfo() -> Systeeminfo:
    """Laadt OpenVINO en FFmpeg echt in, zodat een onvolledige installatie hier meteen opvalt.

    Geeft een RuntimeError als OpenVINO de CPU niet vindt: zonder CPU-plugin kan Cloaky niets
    analyseren, en een lege lijst zou dat verbergen.
    """
    core = ov.Core()
    # Volledige naam per apparaat, bv. "GPU: Intel(R) Iris(R) Xe Graphics (iGPU)"
    apparaten = tuple(
        f"{a}: {core.get_property(a, 'FULL_DEVICE_NAME')}" for a in core.available_devices
    )
    if not any(a.startswith("CPU") for a in apparaten):
        raise RuntimeError(teksten.FOUT_GEEN_CPU)
    # get_version() geeft "2026.5.0-23836-…"; alleen het versienummer is relevant
    return Systeeminfo(str(ov.get_version()).split("-")[0], apparaten, av.ffmpeg_version_info)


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
