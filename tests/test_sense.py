"""Sense-export: lezen, camera's vinden en geblurd terugschrijven (met een nagemaakte export)."""

import shutil
from pathlib import Path

import pytest

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.export import SenseTaak, exporteer_sense
from cloaky.kern.sense import (
    BLOK,
    SenseBron,
    export_wortel,
    lees_fragment,
    open_bron,
    vind_cameras,
)
from tests.conftest import BREEDTE, HOOGTE, SENSE_FPS


def test_cameras_vinden_en_lezen(export: Path) -> None:
    (camera,) = vind_cameras(export)
    assert camera.naam == "Camera 1" and len(camera.fragmenten) == 2
    assert export_wortel(camera.map) == export
    with SenseBron(camera) as bron:
        assert (bron.breedte, bron.hoogte, bron.aantal, bron.fps) == (
            BREEDTE,
            HOOGTE,
            40,
            SENSE_FPS,
        )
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
    taken = [SenseTaak(camera.map, analyse, set())]
    assert exporteer_sense(taken, uit, Modus.PERSOON, lambda g, t: True) == "libx264"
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
    taken = [SenseTaak(camera.map, Analyse({}, "t"), set())]
    assert exporteer_sense(taken, uit, Modus.PERSOON, lambda g, t: False) is None
    assert not uit.exists()


def test_export_naar_bestaande_map_geweigerd(export: Path, tmp_path: Path) -> None:
    (camera,) = vind_cameras(export)
    with pytest.raises(ValueError):
        taken = [SenseTaak(camera.map, Analyse({}, "t"), set())]
        exporteer_sense(taken, tmp_path, Modus.PERSOON, lambda g, t: True)


def test_exporteer_meerdere_camera_s_in_een_keer(export: Path, tmp_path: Path) -> None:
    eerste = vind_cameras(export)[0]
    tweede = eerste.map.with_name("DivaStore_002")
    shutil.copytree(eerste.map, tweede)
    taken = [SenseTaak(c.map, Analyse({}, "t"), set()) for c in vind_cameras(export)]
    gemeld: list[tuple[int, int]] = []

    def voortgang(gedaan: int, totaal: int) -> bool:
        gemeld.append((gedaan, totaal))
        return True

    uit = tmp_path / "uit"
    assert exporteer_sense(taken, uit, Modus.PERSOON, voortgang)
    assert len(vind_cameras(uit)) == 2
    # De voortgang loopt over beide camera's door: 2 x 40 frames
    assert gemeld[-1] == (80, 80) and gemeld[0][1] == 80
