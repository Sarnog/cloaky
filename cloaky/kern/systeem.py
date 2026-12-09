"""Versies en rekenapparaten van OpenVINO en FFmpeg, voor het Over-venster en de zelftest."""

from dataclasses import dataclass

import av
import openvino as ov


@dataclass(frozen=True)
class Systeeminfo:
    openvino: str
    apparaten: tuple[str, ...]
    ffmpeg: str


def systeeminfo() -> Systeeminfo:
    """Laadt OpenVINO en FFmpeg echt in, zodat een onvolledige installatie hier meteen opvalt."""
    core = ov.Core()
    # Volledige naam per apparaat, bv. "GPU: Intel(R) Iris(R) Xe Graphics (iGPU)"
    apparaten = tuple(
        f"{a}: {core.get_property(a, 'FULL_DEVICE_NAME')}" for a in core.available_devices
    )
    # get_version() geeft "2026.5.0-23836-…"; alleen het versienummer is relevant
    return Systeeminfo(str(ov.get_version()).split("-")[0], apparaten, av.ffmpeg_version_info)
