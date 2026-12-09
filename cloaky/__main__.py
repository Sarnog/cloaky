"""Startpunt: `python -m cloaky` of het commando `cloaky`."""

import sys
from importlib.resources import files

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.kern.systeem import systeeminfo


def main() -> int:
    """Start de GUI en geeft de exitcode van de Qt-eventlus terug."""
    app = QApplication(sys.argv)
    app.setApplicationName(teksten.APP_NAAM)
    gui = files("cloaky.gui")
    # Het hele uiterlijk komt uit één stylesheet; widgets bevatten geen losse stijlregels
    app.setStyleSheet(gui.joinpath("thema.qss").read_text(encoding="utf-8"))
    app.setWindowIcon(QIcon(str(gui.joinpath("cloaky.ico"))))
    venster = Hoofdvenster()
    if "--zelftest" in app.arguments():
        # Voor de installer-build: laadt alle onderdelen zonder venster te tonen en stopt dan
        systeeminfo()
        return 0
    venster.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
