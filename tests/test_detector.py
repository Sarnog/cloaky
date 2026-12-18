"""Detector: tegelverdeling en ontdubbelen (het model zelf wordt door de zelftest gedekt)."""

from concurrent.futures import Future
from importlib.resources import files
from itertools import pairwise
from pathlib import Path
from typing import Any, cast

import numpy as np
import pytest
from pytest import MonkeyPatch

from cloaky.kern import detector
from cloaky.kern.detector import (
    MATEN_EXTRA,
    MAX_FIJN,
    MAX_FIJN_EXTRA,
    MODEL_KENTEKEN,
    MODEL_SNEL,
    Detector,
    Gebruik,
    Gemengd,
    Kwaliteit,
    _afgesneden,
    _kentekens,
    _ontdubbel,
    _posities,
    _tegels,
    beschrijf,
    samenvoegen,
)
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def persoon(x1: float, zekerheid: float) -> Persoon:
    return Persoon(Box(x1, 0, x1 + 100, 200), np.zeros((AANTAL_PUNTEN, 3), np.float32), zekerheid)


def test_klein_beeld_is_een_tegel() -> None:
    tegels = list(_tegels(np.zeros((480, 640, 3), np.uint8), None))
    assert [(x, y) for x, y, _ in tegels] == [(0, 0)]


def test_posities_dekken_de_hele_lengte_met_overlap() -> None:
    posities = _posities(2560, 640)
    assert posities[0] == 0
    assert posities[-1] + 640 == 2560
    # Opeenvolgende tegels overlappen
    assert all(b - a < 640 for a, b in pairwise(posities))


def test_zonder_gebieden_alle_schalen_met_gebieden_alleen_daar() -> None:
    beeld = np.zeros((1920, 2560, 3), np.uint8)
    alle = list(_tegels(beeld, None))
    # Hele beeld + 1280-tegels + 640-tegels
    assert len(alle) > 20
    nergens = list(_tegels(beeld, []))
    assert [(x, y, t.shape[:2]) for x, y, t in nergens] == [(0, 0, (1920, 2560))]
    # Een klein bewegend gebied: het hele beeld plus alleen de tegels eromheen
    daar = list(_tegels(beeld, [Box(1000, 1000, 1100, 1200)]))
    assert 1 < len(daar) < 10


def test_afgesneden_alleen_langs_binnenranden() -> None:
    box = Box(500, 100, 512, 200)
    # Tegel 0..512 van een beeld van 1000 breed: rechterrand ligt binnen het beeld
    assert _afgesneden(box, 0, 0, 512, 400, 1000, 400)
    # Dezelfde rechterrand is de beeldrand: niet afgesneden
    assert not _afgesneden(box, 0, 0, 512, 400, 512, 400)


def test_ontdubbel_houdt_zekerste_van_overlappende_boxen() -> None:
    uitkomst = _ontdubbel([persoon(0, 0.5), persoon(5, 0.9), persoon(500, 0.4)])
    assert [p.zekerheid for p in uitkomst] == [0.9, 0.4]


def test_gebieden_geven_hooguit_max_fijn_tegels() -> None:
    beeld = np.zeros((1920, 2560, 3), np.uint8)
    overal = [Box(0, 0, 2560, 1920)]
    tegels = list(_tegels(beeld, overal))
    assert len(tegels) == 1 + MAX_FIJN


def test_zonder_heel_beeld_alleen_fijne_tegels() -> None:
    beeld = np.zeros((1920, 2560, 3), np.uint8)
    assert list(_tegels(beeld, [], heel_beeld=False)) == []
    tegels = list(_tegels(beeld, [Box(0, 0, 2560, 1920)], heel_beeld=False))
    assert len(tegels) == MAX_FIJN
    assert all(t.shape[:2] != (1920, 2560) for _, _, t in tegels)


class _Stub:
    """Doet alsof het een Detector is: levert vaste personen en onthoudt de aanroepen."""

    def __init__(self, duur: float, personen: list[Persoon]) -> None:
        self.tegelduur, self.parallel, self.apparaat = duur, 2, "stub"
        self.gebruik: Gebruik = [({"CPU": "stub"}, duur)]
        self.laatste_tegels = 1
        self.personen = personen
        self.aanroepen: list[tuple[Any, bool]] = []

    def indienen(
        self, beeld: object, gebieden: Any = None, heel_beeld: bool = True
    ) -> "Future[list[Persoon]]":
        self.aanroepen.append((gebieden, heel_beeld))
        toezegging: Future[list[Persoon]] = Future()
        toezegging.set_result(self.personen)
        return toezegging


def test_gemengd_snel_overal_nauwkeurig_op_gebieden() -> None:
    punten = np.zeros((17, 3), np.float32)
    dichtbij = Persoon(Box(0, 0, 10, 20), punten, 0.9)
    ver = Persoon(Box(500, 500, 510, 520), punten, 0.6)
    snel, groot = _Stub(0.01, [dichtbij]), _Stub(0.03, [ver, dichtbij])
    gemengd = Gemengd(cast(Detector, snel), cast(Detector, groot))
    beeld, gebieden = np.zeros((100, 100, 3), np.uint8), [Box(0, 0, 50, 50)]
    # Gebieden: het snelle model alleen het hele beeld, het nauwkeurige alleen de fijne tegels
    assert len(gemengd.indienen(beeld, gebieden).result()) == 2
    assert snel.aanroepen == [([], True)] and groot.aanroepen == [(gebieden, False)]
    # Kosten in tegels van het snelle model: 1 + 3 x 1
    assert gemengd.laatste_tegels == 4
    # Volledige ronde: alleen het snelle model
    gemengd.indienen(beeld)
    assert snel.aanroepen[-1] == (None, True) and len(groot.aanroepen) == 1


def test_gemengd_noemt_hetzelfde_apparaat_een_keer() -> None:
    snel, groot = _Stub(0.01, []), _Stub(0.03, [])
    # Twee modellen op één apparaat: één vermelding met de gemiddelde duur
    assert Gemengd(cast(Detector, snel), cast(Detector, groot)).apparaat == (
        "CPU: stub, 20 ms per tegel"
    )
    # Verschillende apparaten blijven elk apart staan
    groot.gebruik = [({"GPU": "stub"}, 0.03)]
    assert Gemengd(cast(Detector, snel), cast(Detector, groot)).apparaat == (
        "CPU: stub, 10 ms per tegel + GPU: stub, 30 ms per tegel"
    )


def test_overlappende_opstellingen_noemen_elk_apparaat_een_keer() -> None:
    gpu = [({"GPU": "iGPU"}, 0.03)]
    beide = [({"GPU": "iGPU", "CPU": "i5"}, 0.01)]
    # GPU en GPU + CPU delen de GPU: één vermelding met beide apparaten
    assert beschrijf(samenvoegen(gpu, beide)) == "GPU + CPU: iGPU + i5, 20 ms per tegel"
    # Losse apparaten blijven apart
    assert len(samenvoegen(gpu, [({"CPU": "i5"}, 0.05)])) == 2


def test_veel_kleine_gebieden_gaan_voor_een_groot_gebied() -> None:
    beeld = np.zeros((1920, 2560, 3), np.uint8)
    # Eén groot bewegend gebied (bladeren) links, drie kleine (verre personen) rechtsonder
    groot = Box(0, 0, 1200, 1200)
    klein = [Box(2000 + 30 * i, 1500, 2020 + 30 * i, 1560) for i in range(3)]
    tegels = list(_tegels(beeld, [groot, *klein], heel_beeld=False))
    # De eerste fijne tegel bevat alle drie de verre personen
    x, y, uitsnede = tegels[0]
    assert all(
        Box(x, y, x + uitsnede.shape[1], y + uitsnede.shape[0]).overlap(k) == k.breedte * k.hoogte
        for k in klein
    )


def test_voorladen_en_analyse_delen_dezelfde_detector() -> None:
    detector.voorlaad()
    # gedeelde_detector wacht op de achtergrondthread (zelfde slot) en laadt niets dubbel
    assert detector.gedeelde_detector(Kwaliteit.SNEL) is detector.gedeelde_detector(Kwaliteit.SNEL)
    # Ook de rest van het voorladen moet klaar zijn, anders meet het door in een volgende test
    detector.gedeelde_detector(Kwaliteit.GEMENGD)


def test_gekozen_opstelling_wordt_onthouden(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    eerste = Detector()
    bestand = tmp_path / "Cloaky" / "opstelling.json"
    assert bestand.exists()
    # De tweede keer wordt niet opnieuw gemeten: dezelfde meting komt uit het bestand terug
    assert Detector().tegelduur == eerste.tegelduur


def test_kentekens_uit_modeluitvoer() -> None:
    # Per rij: batch x1 y1 x2 y2 klasse zekerheid; onder MIN_KENTEKEN valt weg
    uit = np.array([[0, 100, 200, 160, 220, 0, 0.8], [0, 10, 10, 20, 20, 0, 0.1]], np.float32)
    (kenteken,) = _kentekens(uit, schaal=0.5, dx=0, dy=0, b=640, h=640)
    assert (kenteken.box.x1, kenteken.box.y2) == (200, 440)
    assert kenteken.zekerheid > 0.7


def test_kentekenmodel_heeft_eigen_tegels_en_vindt_een_kenteken() -> None:
    beeld = np.zeros((1080, 1920, 3), np.uint8)
    tegels = list(_tegels(beeld, None, True, MATEN_EXTRA, MAX_FIJN_EXTRA))
    assert {t.shape[:2] for _, _, t in tegels[1:]} == {(640, 640)}
    assert detector.Detector(MODEL_KENTEKEN).detecteer(beeld) == []


class _NepCore:
    """Een OpenVINO-core met vaste apparaten, om de opstellingen te testen zonder GPU."""

    def __init__(self, *apparaten: str) -> None:
        self.available_devices = list(apparaten)


def _namen(core: _NepCore, alleen_cpu: bool = False, keuze: str | None = None) -> list[str]:
    return [o[1] for o in detector._opstellingen(cast(Any, core), alleen_cpu, keuze)]


def test_opstellingen_kennen_een_en_meerdere_gpus() -> None:
    # Eén GPU: "GPU"; meer dan één: GPU.0, GPU.1
    assert _namen(_NepCore("CPU", "GPU")) == ["GPU", "CPU", "AUTO:GPU,CPU"]
    # Een NPU doet mee als apparaat en in de combinatie, maar niet voor het kentekenmodel
    assert _namen(_NepCore("CPU", "GPU", "NPU")) == ["GPU", "NPU", "CPU", "AUTO:GPU,NPU,CPU"]
    assert _namen(_NepCore("CPU", "NPU"), alleen_cpu=True) == ["CPU"]
    assert _namen(_NepCore("CPU", "GPU.0", "GPU.1")) == [
        "GPU.0",
        "GPU.1",
        "CPU",
        "AUTO:GPU.0,GPU.1,CPU",
    ]
    assert _namen(_NepCore("CPU")) == ["CPU"]


def test_opstellingen_vaste_keuze_en_kentekenmodel() -> None:
    core = _NepCore("CPU", "GPU.0", "GPU.1")
    assert _namen(core, keuze="GPU.1") == ["GPU.1"]
    # Een apparaat dat er niet is, is weer automatisch; het kentekenmodel blijft op de CPU
    assert len(_namen(core, keuze="GPU.7")) == 4
    assert _namen(core, alleen_cpu=True, keuze="GPU.1") == ["CPU"]


def test_apparaatkeuze_wordt_bewaard_en_gewist(tmp_path: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert detector.apparaat_keuze() is None
    detector.kies_apparaat("GPU.1")
    assert detector.apparaat_keuze() == "GPU.1"
    detector.kies_apparaat(None)
    assert detector.apparaat_keuze() is None


def test_vast_apparaat_wordt_gebruikt_en_niet_onthouden(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    kies = Detector(apparaat_keuze="CPU")
    assert kies.apparaat.startswith("CPU")
    assert not (tmp_path / "Cloaky" / "opstelling.json").exists()


def test_voertuigen_uit_modeluitvoer() -> None:
    from cloaky.kern.detector import _voertuigen
    from cloaky.kern.typen import Soort

    # Per rij: x1 y1 x2 y2 zekerheid klasse (COCO: 1 fiets, 3 motor, 2 auto, 0 persoon)
    uit = np.array(
        [
            [10, 10, 50, 90, 0.9, 1],
            [100, 10, 150, 90, 0.8, 3],
            [200, 10, 300, 90, 0.7, 2],
            [0, 0, 20, 40, 0.9, 0],
            [0, 0, 20, 40, 0.1, 1],
        ],
        np.float32,
    )
    gevonden = _voertuigen(uit[None], schaal=1.0, dx=0, dy=0, b=640, h=640)
    assert [v.soort for v in gevonden] == [Soort.FIETS, Soort.MOTOR, Soort.AUTO]


def test_ontdubbelen_laat_overlap_van_verschillende_soorten_staan() -> None:
    from cloaky.kern.detector import _ontdubbel
    from cloaky.kern.typen import Box, Persoon, Soort

    punten = np.zeros((17, 3), np.float32)
    auto = Persoon(Box(0, 0, 100, 50), punten, 0.9, soort=Soort.AUTO)
    vracht = Persoon(Box(0, 0, 100, 50), punten, 0.8, soort=Soort.VRACHT)
    dubbel = Persoon(Box(0, 0, 100, 50), punten, 0.7, soort=Soort.AUTO)
    assert _ontdubbel([auto, vracht, dubbel]) == [auto, vracht]


def test_cpu_rekent_altijd_in_f32() -> None:
    # Standaard kiest OpenVINO op processors met bf16 of AMX zelf bf16: daar crashte de CI op
    core = detector.nieuwe_core()
    assert str(core.get_property("CPU", "INFERENCE_PRECISION_HINT")) == "<Type: 'float32'>"


def test_onthouden_meting_hoort_bij_de_cpu_precisie(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    import json

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    Detector()
    (sleutel,) = json.loads((tmp_path / "Cloaky" / "opstelling.json").read_text())
    # Een meting uit de tijd van bf16 (zonder precisie in de sleutel) telt dus niet meer mee
    assert f"|{detector.CPU_REKENEN}|" in sleutel


@pytest.mark.parametrize("model", [MODEL_SNEL, MODEL_KENTEKEN])
def test_voorbewerking_in_het_model_geeft_dezelfde_uitvoer(model: str) -> None:
    # De omzetting (BGR naar RGB, NCHW, 0-1) zit in het model; de uitvoer moet gelijk blijven aan
    # die van het losse model met de omzetting in numpy
    core = detector.nieuwe_core()
    pad = str(files("cloaky.modellen").joinpath(model))
    canvas = np.random.default_rng(1).integers(0, 256, (1, 640, 640, 3), dtype=np.uint8)
    oud = core.compile_model(core.read_model(pad), "CPU")
    klassiek = canvas[0, :, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
    nieuw = core.compile_model(detector.lees_model(core, model), "CPU")
    # De rijen van de uitvoer kunnen bij gelijke scores van volgorde wisselen: vergelijk gesorteerd
    verwacht, gekregen = (np.sort(m(x)[0].ravel()) for m, x in ((oud, klassiek), (nieuw, canvas)))
    assert np.allclose(verwacht, gekregen, atol=1e-2, rtol=1e-3)
