"""Hoofdvenster: de vaste zones (video, tracklijst, tijdlijn, werkbalk) komen hier samen."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QMainWindow

from cloaky import teksten
from cloaky.gui.over import over_venster


class Hoofdvenster(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(teksten.VENSTERTITEL)
        self.resize(1280, 800)
        # Lege staat tot er een video geopend is; objectName koppelt de stijl uit thema.qss
        lege_staat = QLabel(teksten.LEGE_STAAT, alignment=Qt.AlignmentFlag.AlignCenter)
        lege_staat.setObjectName("legeStaat")
        self.setCentralWidget(lege_staat)
        help_menu = self.menuBar().addMenu(teksten.MENU_HELP)
        help_menu.addAction(teksten.MENU_OVER, lambda: over_venster(self).exec())
