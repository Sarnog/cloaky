"""Detector: tegelverdeling en ontdubbelen (het model zelf wordt door de zelftest gedekt)."""

import numpy as np

from cloaky.kern.detector import _afgesneden, _ontdubbel, _tegels
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def persoon(x1: float, zekerheid: float) -> Persoon:
    return Persoon(Box(x1, 0, x1 + 100, 200), np.zeros((AANTAL_PUNTEN, 3), np.float32), zekerheid)


def test_klein_beeld_is_een_tegel() -> None:
    assert [(x, y) for x, y, _ in _tegels(np.zeros((720, 1280, 3), np.uint8))] == [(0, 0)]


def test_tegels_dekken_het_hele_beeld_met_overlap() -> None:
    tegels = list(_tegels(np.zeros((1920, 2560, 3), np.uint8)))
    assert len(tegels) == 4
    # Linksboven begint op (0, 0), rechtsonder eindigt precies op de rand van het beeld
    assert tegels[0][:2] == (0, 0)
    x, y, laatste = tegels[-1]
    assert (x + laatste.shape[1], y + laatste.shape[0]) == (2560, 1920)
    # De tegels overlappen: de tweede begint vóór het einde van de eerste
    assert tegels[1][0] < tegels[0][2].shape[1]


def test_afgesneden_alleen_langs_binnenranden() -> None:
    box = Box(500, 100, 512, 200)
    # Tegel 0..512 van een beeld van 1000 breed: rechterrand ligt binnen het beeld
    assert _afgesneden(box, 0, 0, 512, 400, 1000, 400)
    # Dezelfde rechterrand is de beeldrand: niet afgesneden
    assert not _afgesneden(box, 0, 0, 512, 400, 512, 400)


def test_ontdubbel_houdt_zekerste_van_overlappende_boxen() -> None:
    uitkomst = _ontdubbel([persoon(0, 0.5), persoon(5, 0.9), persoon(500, 0.4)])
    assert [p.zekerheid for p in uitkomst] == [0.9, 0.4]
