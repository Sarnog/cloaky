"""De app zelf: Qt, de modellen en het hoofdvenster (zware imports, na het logboek geladen)."""

import os
import sys
import tempfile
import traceback
from importlib.resources import files
from pathlib import Path

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.thema import start_thema
from cloaky.kern.detector import voorlaad
from cloaky.kern.logboek import logmap
from cloaky.kern.systeem import zelftest

ZELFTEST_LOG = "cloaky-zelftest.log"


def start() -> int:
    """Start de GUI en geeft de exitcode van de Qt-eventlus terug."""
    # Intel-drivers schrijven foutbestanden (kernel.errors.txt) in de werkmap: liever in de logmap
    # dan in de installatiemap of waar de gebruiker toevallig opstartte
    os.chdir(logmap())
    app = QApplication(sys.argv)
    app.setApplicationName(teksten.APP_NAAM)
    gui = files("cloaky.gui")
    # Het hele uiterlijk komt uit één stylesheet; widgets bevatten geen losse stijlregels
    app.setStyleSheet(gui.joinpath("thema.qss").read_text(encoding="utf-8"))
    start_thema()
    app.setWindowIcon(QIcon(str(gui.joinpath("cloaky.ico"))))
    venster = Hoofdvenster()
    if "--zelftest" in app.arguments():
        # Voor de installer-build: laadt alle onderdelen zonder venster te tonen en stopt dan.
        # De app heeft geen console, dus een fout gaat naar een logbestand dat CI uitleest.
        try:
            zelftest()
        except Exception:
            Path(tempfile.gettempdir(), ZELFTEST_LOG).write_text(traceback.format_exc())
            return 1
        return 0
    venster.show()
    # Modellen laden terwijl de gebruiker een video kiest, zodat de eerste analyse direct start
    voorlaad()
    # De lijst met rekenapparaten komt op de achtergrond binnen
    venster.laad_apparaten()
    return app.exec()
