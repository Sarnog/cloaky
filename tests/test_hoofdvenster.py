"""Rooktest: het hoofdvenster start met de juiste titel."""

from pathlib import Path

from PySide6.QtWidgets import QFileDialog, QSlider
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster
from tests.conftest import AANTAL


def test_hoofdvenster_start(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    assert venster.windowTitle() == teksten.VENSTERTITEL


def test_video_openen_vult_afspeelbalk(qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    schuif = venster.findChild(QSlider)
    assert schuif is not None
    assert schuif.maximum() == AANTAL - 1
    assert venster.windowTitle().startswith(video.name)


def test_balk_slepen_pauzeert_afspelen(qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    venster._wissel_afspelen()
    assert venster._timer.isActive()
    # Terugslepen naar het begin mag niet automatisch verder afspelen
    schuif = venster.findChild(QSlider)
    assert schuif is not None
    schuif.setValue(0)
    schuif.setValue(5)
    assert not venster._timer.isActive()
    # Na de korte vertraging springt het beeld naar de laatst gekozen stand
    qtbot.waitUntil(lambda: venster._nummer == 5)
    schuif.setValue(0)
    qtbot.waitUntil(lambda: venster._nummer == 0)
    assert not venster._timer.isActive()
