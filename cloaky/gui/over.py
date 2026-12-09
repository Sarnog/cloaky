"""Over-venster: versie, licentie, bronlink, de gevonden rekenapparaten en de laatste meting."""

from PySide6 import __version__ as qt_versie
from PySide6.QtWidgets import QMessageBox, QWidget

from cloaky import teksten
from cloaky.kern.systeem import systeeminfo


def over_venster(ouder: QWidget, prestatie: str) -> QMessageBox:
    venster = QMessageBox(ouder)
    venster.setWindowTitle(teksten.OVER_TITEL)
    # Het app-icoon in plaats van een standaard informatie-icoon
    venster.setIconPixmap(ouder.windowIcon().pixmap(64))
    tekst = teksten.OVER_TEKST
    try:
        info = systeeminfo()
    except RuntimeError as fout:
        # Een kapotte installatie moet zichtbaar zijn, niet leeg blijven
        tekst += f"<p><b>{fout}</b></p>"
    else:
        tekst += teksten.OVER_ONDERDELEN.format(
            openvino=info.openvino, ffmpeg=info.ffmpeg, qt=qt_versie
        )
        tekst += teksten.OVER_APPARATEN.format(apparaten="<br>".join(info.apparaten))
    venster.setText(tekst + teksten.OVER_PRESTATIE.format(prestatie=prestatie))
    return venster
