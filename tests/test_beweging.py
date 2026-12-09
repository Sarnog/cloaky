"""Beweging: een bewegend object wordt gevonden, een stilstaand beeld levert niets op."""

import numpy as np

from cloaky.kern.beweging import Beweging


def test_beweging_vindt_bewegend_blok() -> None:
    beweging = Beweging()
    leeg = np.full((960, 1280, 3), 90, np.uint8)
    for _ in range(30):
        beweging.gebieden(leeg)
    # Nu verschijnt een blok van 160 x 160 pixels
    beeld = leeg.copy()
    beeld[400:560, 600:760] = 255
    gebieden = beweging.gebieden(beeld)
    assert len(gebieden) == 1
    assert gebieden[0].x1 < 600 < 760 < gebieden[0].x2
    assert gebieden[0].y1 < 400 < 560 < gebieden[0].y2


def test_stilstaand_beeld_geeft_geen_beweging() -> None:
    beweging = Beweging()
    beeld = np.full((960, 1280, 3), 90, np.uint8)
    for _ in range(40):
        gebieden = beweging.gebieden(beeld)
    assert gebieden == []
