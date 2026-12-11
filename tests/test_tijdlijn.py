"""Tijdlijn: stukken in beeld per persoon en de bediening in het hoofdvenster."""

from pathlib import Path

import numpy as np
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QFileDialog
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.tijdlijn import NAAM_BREEDTE, RIJ_HOOGTE
from cloaky.kern.analyse import Analyse
from cloaky.kern.tijdlijn import segmenten
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort


def _persoon() -> Persoon:
    return Persoon(Box(10, 10, 60, 100), np.zeros((AANTAL_PUNTEN, 3), np.float32), 0.9)


def test_segmenten_splitsen_bij_een_gat_en_negeren_een_gemiste_detectie() -> None:
    p = _persoon()
    # Persoon 1: frames 0-2, een gat van één frame (telt niet), 4; en na een lange pauze 20-21
    per_frame = {0: {1: p}, 1: {1: p}, 2: {1: p}, 4: {1: p}, 20: {1: p, 7: p}, 21: {1: p}}
    assert segmenten(per_frame) == {1: [(0, 4), (20, 21)], 7: [(20, 20)]}


def test_tijdlijn_toont_banen_springt_en_kiest(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster.show()
    venster._open()
    # Zonder analyse is er geen tijdlijn
    assert not venster._tijdlijn.isVisible()
    fiets = Soort.FIETS.id_van(1)
    analyse = Analyse({n: {1: _persoon(), fiets: _persoon()} for n in range(5, 15)}, "CPU")
    venster._analyse_klaar(analyse)
    assert venster._tijdlijn.isVisible()
    banen = venster._tijdlijn._banen
    assert [b.id for b in banen._banen] == [1, fiets]
    assert banen.namen() == ["Persoon 1", "Fiets 1"]
    # Een klik in de tweede baan kiest die en zoekt naar dat moment
    breedte = banen.width()
    x = NAAM_BREEDTE + 8 + (breedte - NAAM_BREEDTE - 16) // 2
    QTest.mouseClick(banen, Qt.MouseButton.LeftButton, pos=QPoint(x, RIJ_HOOGTE + 5))
    assert venster._zijpaneel.geselecteerd() == {fiets}
    qtbot.waitUntil(lambda: venster._balk.nummer > 5, timeout=2000)
    # De streep volgt het getoonde frame en een nieuwe naam komt in de tijdlijn
    assert banen._huidig == venster._balk.nummer
    venster._zijpaneel._namen[1].setText("Anna")
    venster._zijpaneel.gewijzigd.emit()
    assert banen.namen()[0] == "Anna"
