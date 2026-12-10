"""Sense-export: lezen, camera's vinden en geblurd terugschrijven (met een nagemaakte export)."""

import struct
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import pytest

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.export import exporteer
from cloaky.kern.sense import (
    BLOK,
    KOP,
    FragmentSchrijver,
    Opname,
    SenseBron,
    export_wortel,
    lees_fragment,
    open_bron,
    vind_cameras,
)

BREEDTE, HOOGTE, FPS = 64, 48, 25
# OLE-datum van het begin; één frame is 1/FPS seconde
START = 46321.5
STAP = 1 / FPS / 86400


def _h264(aantal: int, sleutel_om: int) -> list[tuple[bytes, bool]]:
    """Codeert `aantal` eenvoudige frames; elk `sleutel_om`-de frame is een sleutelframe."""
    context = av.CodecContext.create("libx264", "w")
    context.width, context.height, context.pix_fmt = BREEDTE, HOOGTE, "yuv420p"
    context.framerate = Fraction(FPS)
    context.time_base = Fraction(1, FPS)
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
    map = wortel / "Data" / "Export_test" / "Store" / "DivaStore_001"
    (wortel / "Program").mkdir(parents=True)
    (wortel / "Program" / "SensePlayer.exe").write_bytes(b"speler")
    namen = ["2026-10-26/DVR20261026-100000000", "2026-10-26/DVR20261026-100100000"]
    _maak_fragment(map / (namen[0] + ".Video.data"), 25, START)
    _maak_fragment(map / (namen[1] + ".Video.data"), 15, START + 1)
    blokken = struct.pack("<I", 1)
    for naam, ruimte in zip(namen, (65536, 65536), strict=True):
        blokken += BLOK.pack(naam.encode(), START, 0, ruimte)
    (map / "blocks.index").write_bytes(blokken)
    return wortel


def test_cameras_vinden_en_lezen(export: Path) -> None:
    (camera,) = vind_cameras(export)
    assert camera.naam == "Camera 1" and len(camera.fragmenten) == 2
    assert export_wortel(camera.map) == export
    with SenseBron(camera) as bron:
        assert (bron.breedte, bron.hoogte, bron.aantal, bron.fps) == (BREEDTE, HOOGTE, 40, FPS)
        nummers = [n for n, _ in bron.frames(0)]
        assert nummers == list(range(40))
        # Springen: midden in een GOP begint bij het sleutelframe ervoor, maar levert vanaf `start`
        assert next(n for n, _ in bron.frames(13)) == 13
        # Over de fragmentgrens heen (frame 25 is het eerste van het tweede fragment)
        assert [n for n, _ in bron.frames(24)][:3] == [24, 25, 26]
        assert bron.frame(100) is None


def test_index_komt_overeen_met_data(export: Path) -> None:
    (camera,) = vind_cameras(export)
    data = camera.fragmenten[0]
    kop, opnamen = lees_fragment(data)
    index = data.with_name(data.name.replace(".data", ".index")).read_bytes()
    assert index[:16] == kop
    # (u32 8, u32 0, lengte van record 1), daarna per verder record 20 bytes
    assert len(index) == 16 + 12 + 20 * (len(opnamen) - 1)


def test_open_bron_kiest_sense_voor_mappen(export: Path) -> None:
    (camera,) = vind_cameras(export)
    with open_bron(camera.map) as bron:
        assert isinstance(bron, SenseBron)


def test_exporteer_schrijft_complete_nieuwe_export(export: Path, tmp_path: Path) -> None:
    (camera,) = vind_cameras(export)
    uit = tmp_path / "uit"
    analyse = Analyse({}, "test")
    assert exporteer(camera.map, uit, analyse, set(), Modus.PERSOON, lambda g, t: True) == "libx264"
    # Alles buiten de camera is meegekopieerd, het origineel is onaangeroerd
    assert (uit / "Program" / "SensePlayer.exe").read_bytes() == b"speler"
    (nieuw,) = vind_cameras(uit)
    for oud, gelijk in zip(camera.fragmenten, nieuw.fragmenten, strict=True):
        kop_oud, opnamen_oud = lees_fragment(oud)
        kop_nieuw, opnamen_nieuw = lees_fragment(gelijk)
        assert kop_nieuw == kop_oud
        # Zelfde aantal frames, tijden en sleutelframes; alleen de beelden zijn opnieuw gecodeerd
        assert [(o.tijd, o.sleutel) for o in opnamen_nieuw] == [
            (o.tijd, o.sleutel) for o in opnamen_oud
        ]
    with SenseBron(nieuw) as bron:
        assert [n for n, _ in bron.frames(0)] == list(range(40))
    # blocks.index noemt genoeg ruimte
    blokken = (nieuw.map / "blocks.index").read_bytes()
    assert BLOK.unpack_from(blokken, 4)[3] >= 65536


def test_exporteer_annuleren_ruimt_op(export: Path, tmp_path: Path) -> None:
    (camera,) = vind_cameras(export)
    uit = tmp_path / "uit"
    assert (
        exporteer(camera.map, uit, Analyse({}, "t"), set(), Modus.PERSOON, lambda g, t: False)
        is None
    )
    assert not uit.exists()


def test_export_naar_bestaande_map_geweigerd(export: Path, tmp_path: Path) -> None:
    (camera,) = vind_cameras(export)
    with pytest.raises(ValueError):
        exporteer(camera.map, tmp_path, Analyse({}, "t"), set(), Modus.PERSOON, lambda g, t: True)
