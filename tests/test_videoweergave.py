"""Videoweergave: zoomen houdt het punt onder de muis staan, en tekenen levert hoekpunten."""

import numpy as np
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from cloaky.gui.videoweergave import Kader, Maskerweergave, Videoweergave
from cloaky.kern.masker import Punt, Vorm
from cloaky.kern.typen import Box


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
        [Maskerweergave(0, Vorm.RECHTHOEK, ((100.0, 100.0), (200.0, 180.0)), True, True, "M1")],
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


def test_namen_staan_als_label_bij_de_kaders(qtbot: QtBot) -> None:
    weergave = _weergave(qtbot)
    weergave.toon(
        np.zeros((360, 640, 3), np.uint8),
        [
            Kader(1, Box(100, 100, 200, 300), True, "Jan", False),
            Kader(1, Box(300, 0, 400, 200), False, "Els", True),
        ],
        [],
    )
    plaatje = weergave.grab().toImage()
    # Het label ligt boven het kader en heeft de kaderkleur: rond (101, 95) is het niet zwart
    pixel = plaatje.pixelColor(102, 95)
    assert (pixel.red(), pixel.green(), pixel.blue()) != (0, 0, 0)
    # Bovenaan het beeld valt het label binnen het kader (Els staat tegen de bovenrand)
    assert plaatje.pixelColor(302, 5).red() > 100


def test_rechtsklik_op_kader_of_masker_opent_menu_maar_slepen_verschuift(qtbot: QtBot) -> None:
    weergave = _weergave(qtbot)
    weergave.toon(
        np.zeros((360, 640, 3), np.uint8),
        [Kader(7, Box(100, 100, 300, 300), True, "1", False)],
        [Maskerweergave(2, Vorm.RECHTHOEK, ((400.0, 100.0), (500.0, 200.0)), True, False, "M3")],
    )
    kader, masker = [], []
    weergave.kader_menu.connect(lambda i, _: kader.append(i))
    weergave.masker_menu.connect(lambda i, _: masker.append(i))
    rechts = Qt.MouseButton.RightButton
    for punt in (QPointF(150, 150), QPointF(450, 150)):
        QTest.mousePress(weergave, rechts, pos=punt.toPoint())
        QTest.mouseRelease(weergave, rechts, pos=punt.toPoint())
    assert kader == [7] and masker == [2]
    # Een rechter muisknop die versleept wordt is verschuiven en opent geen menu
    QTest.mousePress(weergave, rechts, pos=QPointF(150, 150).toPoint())
    QTest.mouseRelease(weergave, rechts, pos=QPointF(190, 150).toPoint())
    assert kader == [7]
