"""Detector: tegelverdeling en ontdubbelen (het model zelf wordt door de zelftest gedekt)."""

from itertools import pairwise

import numpy as np

from cloaky.kern.detector import MAX_FIJN, _afgesneden, _ontdubbel, _posities, _tegels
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
