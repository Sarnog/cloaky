"""Videoweergave: zoomen houdt het punt onder de muis staan, en tekenen levert hoekpunten."""

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from cloaky.gui.videoweergave import Videoweergave
from cloaky.kern.masker import Punt, Vorm


def _weergave(qtbot: QtBot) -> Videoweergave:
    weergave = Videoweergave()
    qtbot.addWidget(weergave)
    weergave.resize(640, 360)
    weergave.toon(np.zeros((360, 640, 3), np.uint8), [], [])
    return weergave


def test_zoomen_houdt_het_punt_onder_de_muis_vast(qtbot: QtBot) -> None:
    weergave = _weergave(qtbot)
    anker = QPointF(100, 80)
    voor = weergave._naar_beeld(anker)
    weergave.zoom_stap(4, anker)
    na = weergave._naar_beeld(anker)
    assert weergave._zoom > 1
    assert abs(voor[0] - na[0]) < 1e-6 and abs(voor[1] - na[1]) < 1e-6
    # Helemaal uitzoomen herstelt het beeld
    weergave.zoom_stap(-40)
    assert weergave._zoom == 1.0 and weergave._pan == QPointF(0, 0)


def test_rechthoek_slepen_en_veelhoek_klikken_geven_hoekpunten(qtbot: QtBot) -> None:
    weergave = _weergave(qtbot)
    getekend: list[tuple[Vorm, tuple[Punt, ...]]] = []
    weergave.getekend.connect(lambda vorm, punten: getekend.append((vorm, punten)))
    weergave.start_tekenen(Vorm.RECHTHOEK)
    QTest.mousePress(weergave, Qt.MouseButton.LeftButton, pos=QPointF(100, 100).toPoint())
    QTest.mouseMove(weergave, QPointF(200, 180).toPoint())
    QTest.mouseRelease(weergave, Qt.MouseButton.LeftButton, pos=QPointF(200, 180).toPoint())
    assert getekend[0][0] is Vorm.RECHTHOEK and len(getekend[0][1]) == 2
    weergave.start_tekenen(Vorm.VEELHOEK)
    for x, y in ((50, 50), (150, 50), (100, 150)):
        QTest.mouseClick(weergave, Qt.MouseButton.LeftButton, pos=QPointF(x, y).toPoint())
    QTest.keyClick(weergave, Qt.Key.Key_Return)
    assert getekend[1][0] is Vorm.VEELHOEK and len(getekend[1][1]) == 3


def test_gekozen_masker_slepen_geeft_verschoven_hoekpunten(qtbot: QtBot) -> None:
    weergave = _weergave(qtbot)
    # Weergave 640x360 op een frame van 640x360: widgetpixels zijn framepixels
    weergave.toon(
        np.zeros((360, 640, 3), np.uint8),
        [],
        [(Vorm.RECHTHOEK, ((100.0, 100.0), (200.0, 180.0)), True, True)],
    )
    verplaatst: list[tuple[Punt, ...]] = []
    weergave.verplaatst.connect(verplaatst.append)
    QTest.mousePress(weergave, Qt.MouseButton.LeftButton, pos=QPointF(150, 140).toPoint())
    QTest.mouseMove(weergave, QPointF(170, 150).toPoint())
    QTest.mouseRelease(weergave, Qt.MouseButton.LeftButton, pos=QPointF(170, 150).toPoint())
    assert len(verplaatst) == 1
    (x1, y1), (x2, y2) = verplaatst[0]
    assert (round(x2 - x1), round(y2 - y1)) == (100, 80)
    assert round(x1) == 120 and round(y1) == 110
