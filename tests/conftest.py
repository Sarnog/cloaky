"""Gedeelde testinstellingen en een synthetische testvideo."""

import os
import struct
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest

from cloaky.kern.sense import BLOK, KOP, FragmentSchrijver, Opname

# GUI-tests zonder zichtbaar venster: werkt lokaal én in CI zonder scherm
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Tests verwachten de Nederlandse teksten, ongeacht de taal van de pc waarop ze draaien
os.environ["CLOAKY_TAAL"] = "nl"

FPS = 10
AANTAL = 20


@pytest.fixture
def video(tmp_path: Path) -> Path:
    """Korte video van 20 frames met een lichte vlek die naar rechts schuift (geen persoon)."""
    pad = tmp_path / "test.mp4"
    with av.open(str(pad), "w") as uit:
        stroom = uit.add_stream("mpeg4", rate=FPS)
        stroom.width, stroom.height, stroom.pix_fmt = 320, 240, "yuv420p"
        for n in range(AANTAL):
            beeld = np.zeros((240, 320, 3), np.uint8)
            beeld[100:140, 10 + n * 10 : 50 + n * 10] = 255
            uit.mux(stroom.encode(av.VideoFrame.from_ndarray(beeld, format="bgr24")))
        uit.mux(stroom.encode())
    return pad


# Afmetingen en snelheid van de nagemaakte Sense-export
BREEDTE, HOOGTE, SENSE_FPS = 64, 48, 25
# OLE-datum van het begin; één frame is 1/SENSE_FPS seconde
START = 46321.5
STAP = 1 / SENSE_FPS / 86400


def _h264(aantal: int, sleutel_om: int) -> list[tuple[bytes, bool]]:
    """Codeert `aantal` eenvoudige frames; elk `sleutel_om`-de frame is een sleutelframe."""
    context = av.CodecContext.create("libx264", "w")
    context.width, context.height, context.pix_fmt = BREEDTE, HOOGTE, "yuv420p"
    context.framerate = Fraction(SENSE_FPS)
    context.time_base = Fraction(1, SENSE_FPS)
    context.options = {
        "preset": "ultrafast",
        "x264-params": "bframes=0:scenecut=0:keyint=infinite:forced-idr=1:repeat-headers=1",
    }
    context.open()
    pakketten = []
    for i in range(aantal):
        beeld = np.full((HOOGTE, BREEDTE, 3), (i * 7) % 255, np.uint8)
        frame = av.VideoFrame.from_ndarray(beeld, format="bgr24")
        frame.pts = i
        if i % sleutel_om == 0:
            frame.pict_type = av.video.frame.PictureType.I
        pakketten += [(bytes(p), p.is_keyframe) for p in context.encode(frame)]
    pakketten += [(bytes(p), p.is_keyframe) for p in context.encode(None)]
    return pakketten


def _maak_fragment(pad: Path, aantal: int, begin: float) -> None:
    """Schrijft een fragment zoals de Sense-recorder het doet (via onze eigen schrijver)."""
    pad.parent.mkdir(parents=True, exist_ok=True)
    pakketten = _h264(aantal, 10)
    opnamen = [
        Opname(0, begin + i * STAP, 0, key, begin, 0) for i, (_, key) in enumerate(pakketten)
    ]
    schrijver = FragmentSchrijver(pad, KOP.pack(b"DIVA", 2, begin), opnamen)
    for beeld, sleutel in pakketten:
        schrijver.schrijf(beeld, sleutel)
    schrijver.sluit()


@pytest.fixture
def export(tmp_path: Path) -> Path:
    """Een export met één camera van twee fragmenten (25 en 15 frames)."""
    wortel = tmp_path / "SenseExport_test"
    camera_map = wortel / "Data" / "Export_test" / "Store" / "DivaStore_001"
    (wortel / "Program").mkdir(parents=True)
    (wortel / "Program" / "SensePlayer.exe").write_bytes(b"speler")
    namen = ["2026-10-26/DVR20261026-100000000", "2026-10-26/DVR20261026-100100000"]
    _maak_fragment(camera_map / (namen[0] + ".Video.data"), 25, START)
    _maak_fragment(camera_map / (namen[1] + ".Video.data"), 15, START + 1)
    blokken = struct.pack("<I", 1)
    for naam, ruimte in zip(namen, (65536, 65536), strict=True):
        blokken += BLOK.pack(naam.encode(), START, 0, ruimte)
    (camera_map / "blocks.index").write_bytes(blokken)
    return wortel


@pytest.fixture(autouse=True)
def _eigen_datamap(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Elke test bewaart zijn analyses in een eigen map, nooit in die van de echte gebruiker."""
    monkeypatch.setenv("CLOAKY_DATAMAP", str(tmp_path_factory.mktemp("lokaal")))
