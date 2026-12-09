"""Over-venster: versie, licentie, bronlink en de gevonden rekenapparaten."""

from PySide6 import __version__ as qt_versie
from PySide6.QtWidgets import QMessageBox, QWidget

from cloaky import teksten
from cloaky.kern.systeem import systeeminfo


def over_venster(ouder: QWidget) -> QMessageBox:
    info = systeeminfo()
    venster = QMessageBox(ouder)
    venster.setWindowTitle(teksten.OVER_TITEL)
    # Het app-icoon in plaats van een standaard informatie-icoon
    venster.setIconPixmap(ouder.windowIcon().pixmap(64))
    venster.setText(
        teksten.OVER_TEKST
        + teksten.OVER_ONDERDELEN.format(openvino=info.openvino, ffmpeg=info.ffmpeg, qt=qt_versie)
        + teksten.OVER_APPARATEN.format(apparaten="<br>".join(info.apparaten))
    )
    return venster
