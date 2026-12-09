"""Blur: alleen het gekozen gebied verandert, het origineel blijft ongemoeid."""

import numpy as np

from cloaky.kern.blur import Modus, blur_frame, hoofdbox
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def test_persoon_wordt_gepixeld_en_rest_blijft() -> None:
    beeld = np.random.default_rng(1).integers(0, 255, (200, 300, 3), dtype=np.uint8)
    persoon = Persoon(Box(100, 50, 160, 150), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0)
    geblurd = blur_frame(beeld, [persoon], Modus.PERSOON)
    assert not np.array_equal(geblurd[60:140, 110:150], beeld[60:140, 110:150])
    # Buiten de box (met marge) is niets veranderd; het ingevoerde beeld ook niet
    assert np.array_equal(geblurd[:, :70], beeld[:, :70])
    assert np.array_equal(blur_frame(beeld, [], Modus.PERSOON), beeld)


def test_hoofdbox_volgt_hoofdpunten_en_valt_terug_op_bovenkant() -> None:
    punten = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    punten[0:5] = [[100, 60, 1], [95, 55, 1], [105, 55, 1], [88, 58, 1], [112, 58, 1]]
    met = hoofdbox(Persoon(Box(60, 30, 140, 230), punten, 1.0))
    assert met.x1 < 100 < met.x2
    assert met.y1 < 58 < met.y2
    # Zonder zichtbare hoofdpunten (rug naar de camera): hoofd aan de bovenkant van de box
    zonder = hoofdbox(Persoon(Box(60, 30, 140, 230), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0))
    assert zonder.midden[0] == 100
    assert zonder.y1 < 30 + 0.12 * 200 < zonder.y2 + 30
