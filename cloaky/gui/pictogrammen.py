"""Afspeelpictogrammen, getekend als vectoren: overal even scherp en in de kleur van het thema."""

from enum import Enum

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap, QPolygonF

# De tekening gebruikt een raster van 24 x 24; getekend op dubbele resolutie voor scherpe randen
RASTER = 24
# Kleuren voor vooruit en achteruit; leesbaar op een licht en een donker thema
GROEN = QColor("#2e9e4f")
ROOD = QColor("#d64545")
# De zachte kant van het kleurverloop (langzaam); de volle kleur hoort bij de hoogste snelheid
GROEN_ZACHT = QColor("#9fd3ae")
ROOD_ZACHT = QColor("#eaa7a7")
PIXELS = 72


class Pictogram(Enum):
    """Een rij vormen: ("b", x, breedte) is een balk, ("l"/"r", van, tot) een driehoek."""

    BEGIN = (("b", 4, 3), ("l", 8, 20))
    TERUG_GROOT = (("l", 3, 12), ("l", 12, 21))
    STAP_TERUG = (("l", 4, 16), ("b", 17, 3))
    ACHTERUIT = (("l", 6, 19),)
    SPEEL = (("r", 5, 18),)
    PAUZE = (("b", 6, 4), ("b", 14, 4))
    STAP_VOORUIT = (("b", 4, 3), ("r", 8, 20))
    VOORUIT_GROOT = (("r", 3, 12), ("r", 12, 21))
    EINDE = (("r", 4, 16), ("b", 17, 3))


def pictogram(soort: Pictogram, kleur: QColor | None = None) -> QIcon:
    """Het pictogram in `kleur`, of anders de tekstkleur van het huidige kleurenschema."""
    kaart = QPixmap(PIXELS, PIXELS)
    kaart.fill(Qt.GlobalColor.transparent)
    painter = QPainter(kaart)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(PIXELS / RASTER, PIXELS / RASTER)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(kleur or QGuiApplication.palette().buttonText())
    boven, onder = 5, 19
    for vorm, a, b in soort.value:
        if vorm == "b":
            painter.drawRect(a, boven, b, onder - boven)
        else:
            # Een driehoek wijst naar links ("l", punt bij `a`) of rechts ("r", punt bij `b`)
            punt, voet = (a, b) if vorm == "l" else (b, a)
            painter.drawPolygon(
                QPolygonF([QPointF(voet, boven), QPointF(punt, 12), QPointF(voet, onder)])
            )
    painter.end()
    return QIcon(kaart)
