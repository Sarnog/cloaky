"""Een object volgen met het ViT-model: uitsnede, volgen over frames en kiezen van het apparaat."""

import numpy as np
import openvino as ov
from pytest import MonkeyPatch

from cloaky.kern import objectvolger
from cloaky.kern.detector import rekenapparaten
from cloaky.kern.objectvolger import ZOEKEN, ObjectVolger, _uitsnede, volgmodel

RNG = np.random.default_rng(1)
ACHTERGROND = RNG.integers(0, 60, (240, 320, 3), dtype=np.uint8)
# Een herkenbaar patroon (geen effen vlak) dat het model kan volgen
PATROON = RNG.integers(100, 255, (50, 50, 3), dtype=np.uint8)


def _beeld(x: int) -> np.ndarray:
    beeld = ACHTERGROND.copy()
    beeld[100:150, x : x + 50] = PATROON
    return beeld


def test_uitsnede_vult_buiten_het_beeld_op() -> None:
    beeld = np.full((100, 100, 3), 255, np.uint8)
    invoer, schaal = _uitsnede(beeld, (0.0, 0.0, 20.0, 20.0), *ZOEKEN)
    assert invoer.shape == (1, 3, 256, 256)
    # Het object staat in de hoek: links boven van de uitsnede ligt buiten het beeld (zwart)
    assert invoer[0, :, 0, 0].max() < invoer[0, :, 128, 128].min()
    assert schaal == 256 / 80


def test_volgt_een_bewegend_object() -> None:
    volger = ObjectVolger()
    volger.start(_beeld(20), (20.0, 100.0, 50.0, 50.0))
    vak = None
    for n in range(1, 11):
        vak = volger.volg(_beeld(20 + 6 * n))
    assert vak is not None
    # Na 10 frames van 6 px staat het patroon op x=80
    assert abs(vak[0] - 80) < 15 and abs(vak[1] - 100) < 15


def test_object_dat_verdwijnt_geeft_none() -> None:
    volger = ObjectVolger()
    volger.start(_beeld(100), (100.0, 100.0, 50.0, 50.0))
    assert volger.volg(ACHTERGROND) is None


def test_gekozen_apparaat_wordt_gebruikt_en_onbekend_valt_terug() -> None:
    cpu = volgmodel("CPU")
    assert cpu.apparaat == "CPU" and cpu.duur > 0 and "CPU" in cpu.beschrijving
    # Een apparaat dat er niet is, wordt automatisch gekozen uit wat er wel is
    assert volgmodel("GPU.9").apparaat in rekenapparaten()


def test_defect_vastgezet_apparaat_valt_terug_op_de_rest(monkeypatch: MonkeyPatch) -> None:
    echte = ov.Core.compile_model

    def compileer(self: ov.Core, model: ov.Model, apparaat: str, opties: dict[str, str]) -> object:
        if apparaat == "GPU.7":
            raise RuntimeError("driver defect")
        return echte(self, model, apparaat, opties)

    monkeypatch.setattr(objectvolger, "rekenapparaten", lambda: {"GPU.7": "kapot", "CPU": "cpu"})
    monkeypatch.setattr(ov.Core, "compile_model", compileer)
    assert volgmodel("GPU.7").apparaat == "CPU"
