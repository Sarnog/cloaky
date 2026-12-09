"""Rooktest: het hoofdvenster start met de juiste titel."""

from pytestqt.qtbot import QtBot

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster


def test_hoofdvenster_start(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    assert venster.windowTitle() == teksten.VENSTERTITEL
