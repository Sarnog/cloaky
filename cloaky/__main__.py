"""Startpunt: `python -m cloaky` of het commando `cloaky`."""

import sys
from importlib.resources import files

from PySide6.QtWidgets import QApplication

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster


def main() -> int:
    """Start de GUI en geeft de exitcode van de Qt-eventlus terug."""
    app = QApplication(sys.argv)
    app.setApplicationName(teksten.APP_NAAM)
    # Het hele uiterlijk komt uit één stylesheet; widgets bevatten geen losse stijlregels
    app.setStyleSheet(files("cloaky.gui").joinpath("thema.qss").read_text(encoding="utf-8"))
    venster = Hoofdvenster()
    venster.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
