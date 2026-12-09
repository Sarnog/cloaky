"""Toont het huidige frame met de kaders van gevonden personen; klikken kiest een persoon."""

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QImage, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import QWidget

from cloaky import teksten
from cloaky.kern.bron import Beeld
from cloaky.kern.typen import Box


class Videoweergave(QWidget):
    # Klikpunt in pixels van het frame (niet van het widget)
    geklikt = Signal(float, float)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("videoweergave")
        # Nodig om de achtergrond uit thema.qss op een eigen widget te tonen
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumSize(640, 360)
        self._beeld: Beeld | None = None
        # (box, aangevinkt) per persoon; aangevinkte personen worden geblurd
        self._kaders: list[tuple[Box, bool]] = []

    def toon(self, beeld: Beeld, kaders: list[tuple[Box, bool]]) -> None:
        self._beeld, self._kaders = beeld, kaders
        self.update()

    def leeg(self) -> None:
        self._beeld, self._kaders = None, []
        self.update()

    def _doelrect(self, beeld: Beeld) -> tuple[QRectF, float]:
        """Waar het frame past (gecentreerd, verhouding behouden) en de schaal daarvoor."""
        hoogte, breedte = beeld.shape[:2]
        schaal = min(self.width() / breedte, self.height() / hoogte)
        b, h = breedte * schaal, hoogte * schaal
        return QRectF((self.width() - b) / 2, (self.height() - h) / 2, b, h), schaal

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        if self._beeld is None:
            painter.setPen(self.palette().placeholderText().color())
            painter.setFont(self.font())
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, teksten.LEGE_STAAT)
            return
        hoogte, breedte = self._beeld.shape[:2]
        rect, schaal = self._doelrect(self._beeld)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # QImage deelt het geheugen van de array, die tot na het tekenen in self._beeld blijft
        painter.drawImage(
            rect,
            QImage(self._beeld.data, breedte, hoogte, breedte * 3, QImage.Format.Format_BGR888),
        )
        palet = self.palette()
        for box, aangevinkt in self._kaders:
            kleur = palet.highlight().color() if aangevinkt else palet.mid().color()
            painter.setPen(QPen(kleur, 3 if aangevinkt else 1.5))
            painter.drawRect(
                QRectF(
                    rect.x() + box.x1 * schaal,
                    rect.y() + box.y1 * schaal,
                    box.breedte * schaal,
                    box.hoogte * schaal,
                )
            )

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._beeld is None:
            return
        rect, schaal = self._doelrect(self._beeld)
        punt: QPointF = (event.position() - rect.topLeft()) / schaal
        self.geklikt.emit(punt.x(), punt.y())
