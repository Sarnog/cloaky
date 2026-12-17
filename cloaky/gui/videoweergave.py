"""Toont het huidige frame met kaders en maskers; inzoomen, verschuiven en maskers tekenen."""

from typing import NamedTuple

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, Signal, SignalInstance
from PySide6.QtGui import (
    QColor,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
    QPolygonF,
    QWheelEvent,
)
from PySide6.QtWidgets import QWidget

from cloaky import teksten
from cloaky.kern.bron import Beeld
from cloaky.kern.masker import Punt, Vorm
from cloaky.kern.typen import Box

# Zoomgrenzen (1 = het hele frame past) en de factor per stap van het muiswiel of de sneltoets
MAX_ZOOM = 16.0
ZOOM_STAP = 1.25
# Een getekende rechthoek of ellips moet minstens zoveel beeldpixels groot zijn
MIN_VORM = 4.0
# Een rechtermuisklik die minder dan dit (schermpixels) beweegt opent het menu, anders verschuift
# hij het beeld
KLIK_MARGE = 4
# Kader om iets dat niet geblurd wordt: een vaste grijstint, leesbaar op beeld in elk thema
NIET_GEBLURD = QColor(160, 160, 160)


def _omlijning(punten: tuple[Punt, ...]) -> QRectF:
    """De kleinste rechthoek om de punten (in pixels van het frame)."""
    return QPolygonF([QPointF(x, y) for x, y in punten]).boundingRect()


class Kader(NamedTuple):
    """Het kader van één persoon (of voertuig of kenteken) in beeld."""

    id: int
    box: Box
    geblurd: bool
    label: str
    gekozen: bool


class Maskerweergave(NamedTuple):
    """Een handmatig masker in beeld; `rij` is zijn plaats in de maskerlijst van de sessie."""

    rij: int
    vorm: Vorm
    punten: tuple[Punt, ...]
    geblurd: bool
    gekozen: bool
    label: str


class Videoweergave(QWidget):
    # Een klik of opgetrokken kader in pixels van het frame (niet van het widget): x1, y1, x2, y2
    # (bij een klik vallen begin en eind samen) en of het aan de keuze wordt toegevoegd (Ctrl/Shift)
    gekozen = Signal(float, float, float, float, bool)
    # Dubbelklik op het beeld
    dubbelgeklikt = Signal()
    # Dubbelklik op het label van een kader (persoon-id) of masker (index): naam wijzigen
    kader_hernoemen = Signal(int)
    masker_hernoemen = Signal(int)
    # Rechtsklik (zonder slepen) op een kader of masker: het id of de index en de plek op het scherm
    kader_menu = Signal(int, QPoint)
    masker_menu = Signal(int, QPoint)
    # Een voltooide tekening: de vorm en de hoekpunten in pixels van het frame
    getekend = Signal(Vorm, tuple)
    # Het gekozen masker is met de muis verplaatst: de nieuwe hoekpunten in pixels van het frame
    verplaatst = Signal(tuple)

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("videoweergave")
        # Nodig om de achtergrond uit thema.qss op een eigen widget te tonen
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setMinimumSize(640, 360)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._beeld: Beeld | None = None
        self._kaders: list[Kader] = []
        # Waar de labels in het laatst getekende beeld staan: (vak, signaal voor hernoemen, id)
        self._labels: list[tuple[QRectF, SignalInstance, int]] = []
        self._maskers: list[Maskerweergave] = []
        self._zoom = 1.0
        # Verschuiving van het frame ten opzichte van het midden, in widgetpixels
        self._pan = QPointF(0, 0)
        self._pan_vanaf: QPointF | None = None
        # Waar de rechter muisknop is ingedrukt: zonder te slepen is het een klik voor het menu
        self._rechts_vanaf: QPointF | None = None
        # Tekenmodus: de vorm die getekend wordt, de punten tot nu toe en de muispositie
        self._tekenvorm: Vorm | None = None
        self._tekenpunten: list[Punt] = []
        self._muis: Punt | None = None
        # Waar een kader om personen begon (muis ingedrukt op leeg beeld)
        self._kader_vanaf: Punt | None = None
        # Slepen van het gekozen masker: waar de muis begon en welk masker (index in _maskers)
        self._sleep_vanaf: Punt | None = None
        self._sleep_index = 0
        self._sleep_oorspronkelijk: tuple[Punt, ...] = ()

    def toon(self, beeld: Beeld, kaders: list[Kader], maskers: list[Maskerweergave]) -> None:
        self._beeld, self._kaders, self._maskers = beeld, kaders, maskers
        self.update()

    def leeg(self) -> None:
        self._beeld, self._kaders, self._maskers = None, [], []
        self.herstel_zoom()
        self.stop_tekenen()

    # --- zoomen en verschuiven ----------------------------------------------------------

    def herstel_zoom(self) -> None:
        self._zoom, self._pan = 1.0, QPointF(0, 0)
        self.update()

    def zoom_stap(self, stappen: float, anker: QPointF | None = None) -> None:
        """Zoomt in (positief) of uit; het punt onder `anker` (standaard midden) blijft staan."""
        if self._beeld is None:
            return
        anker = anker if anker is not None else QPointF(self.width() / 2, self.height() / 2)
        rect, schaal = self._doelrect(self._beeld)
        punt = (anker - rect.topLeft()) / schaal
        nieuw = min(max(self._zoom * ZOOM_STAP**stappen, 1.0), MAX_ZOOM)
        schaal *= nieuw / self._zoom
        self._zoom = nieuw
        if nieuw == 1.0:
            self._pan = QPointF(0, 0)
        else:
            hoogte, breedte = self._beeld.shape[:2]
            midden = QPointF(
                (self.width() - breedte * schaal) / 2, (self.height() - hoogte * schaal) / 2
            )
            self._pan = anker - punt * schaal - midden
        self.update()

    def _doelrect(self, beeld: Beeld) -> tuple[QRectF, float]:
        """Waar het frame staat (gecentreerd, verhouding behouden, met zoom) en de schaal."""
        hoogte, breedte = beeld.shape[:2]
        schaal = min(self.width() / breedte, self.height() / hoogte) * self._zoom
        b, h = breedte * schaal, hoogte * schaal
        x = (self.width() - b) / 2 + self._pan.x()
        y = (self.height() - h) / 2 + self._pan.y()
        return QRectF(x, y, b, h), schaal

    def _naar_beeld(self, positie: QPointF) -> Punt:
        assert self._beeld is not None
        rect, schaal = self._doelrect(self._beeld)
        punt = (positie - rect.topLeft()) / schaal
        return punt.x(), punt.y()

    # --- maskers tekenen ----------------------------------------------------------------

    def start_tekenen(self, vorm: Vorm) -> None:
        """Volgende muisacties tekenen een masker: slepen (ellips, rechthoek) of klikken."""
        self._tekenvorm, self._tekenpunten, self._muis = vorm, [], None
        self.setFocus()
        self.update()

    def stop_tekenen(self) -> None:
        self._tekenvorm, self._tekenpunten, self._muis = None, [], None
        self.update()

    def _rond_af(self) -> None:
        vorm, punten = self._tekenvorm, tuple(self._tekenpunten)
        self.stop_tekenen()
        if vorm is not None:
            self.getekend.emit(vorm, punten)

    # --- tekenen op het scherm ----------------------------------------------------------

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

        def scherm(punt: Punt) -> QPointF:
            return QPointF(rect.x() + punt[0] * schaal, rect.y() + punt[1] * schaal)

        # De labels van dit beeld, om er met een dubbelklik de naam van te wijzigen
        self._labels = []
        for kader in self._kaders:
            kleur = palet.highlight().color() if kader.geblurd else NIET_GEBLURD
            vak = QRectF(scherm((kader.box.x1, kader.box.y1)), scherm((kader.box.x2, kader.box.y2)))
            if kader.gekozen:
                # Gekozen personen vallen op: gele dikke rand met lichte vulling
                painter.fillRect(vak, QColor(255, 200, 0, 50))
                kleur = QColor(255, 200, 0)
            painter.setPen(QPen(kleur, 4 if kader.gekozen else 3 if kader.geblurd else 1.5))
            painter.drawRect(vak)
            if kader.label:
                label = self._teken_naam(painter, vak, kader.label, kleur, max(rect.top(), 0))
                self._labels.append((label, self.kader_hernoemen, kader.id))
        for masker in self._maskers:
            kleur = palet.highlight().color() if masker.geblurd else NIET_GEBLURD
            painter.setPen(QPen(kleur, 4 if masker.gekozen else 2, Qt.PenStyle.DashLine))
            hoeken = [scherm(p) for p in masker.punten]
            self._teken_vorm(painter, masker.vorm, hoeken)
            vak = QPolygonF(hoeken).boundingRect()
            label = self._teken_naam(painter, vak, masker.label, kleur, max(rect.top(), 0))
            self._labels.append((label, self.masker_hernoemen, masker.rij))
        if self._kader_vanaf is not None and self._muis:
            painter.setPen(QPen(palet.highlight().color(), 1, Qt.PenStyle.DashLine))
            painter.drawRect(QRectF(scherm(self._kader_vanaf), scherm(self._muis)).normalized())
        if self._tekenvorm is not None and self._tekenpunten:
            painter.setPen(QPen(palet.highlight().color(), 2, Qt.PenStyle.DotLine))
            huidig = [scherm(p) for p in self._tekenpunten]
            if self._muis:
                huidig.append(scherm(self._muis))
            self._teken_vorm(painter, self._tekenvorm, huidig, open_lijn=True)

    def _teken_naam(
        self, painter: QPainter, vak: QRectF, naam: str, kleur: QColor, boven: float
    ) -> QRectF:
        """Zet de naam als leesbaar label (kleur van het kader) boven het kader."""
        lettertype = painter.font()
        lettertype.setBold(True)
        painter.setFont(lettertype)
        label = QRectF(painter.fontMetrics().boundingRect(naam)).adjusted(-4, -2, 4, 2)
        label.moveBottomLeft(vak.topLeft())
        # Bovenaan het beeld (niet het venster: er kunnen balken omheen staan) is er boven het
        # kader geen plek: dan binnen het kader
        if label.top() < boven:
            label.moveTopLeft(vak.topLeft())
        painter.fillRect(label, kleur)
        # Zwarte of witte letters, wat het best leesbaar is op de kaderkleur
        painter.setPen(Qt.GlobalColor.black if kleur.lightness() > 128 else Qt.GlobalColor.white)
        painter.drawText(label, Qt.AlignmentFlag.AlignCenter, naam)
        return label

    @staticmethod
    def _teken_vorm(
        painter: QPainter, vorm: Vorm, punten: list[QPointF], open_lijn: bool = False
    ) -> None:
        if vorm is Vorm.VEELHOEK:
            teken = painter.drawPolyline if open_lijn else painter.drawPolygon
            teken(QPolygonF(punten))
        elif len(punten) >= 2:
            vak = QRectF(punten[0], punten[1]).normalized()
            (painter.drawEllipse if vorm is Vorm.ELLIPS else painter.drawRect)(vak)

    # --- muis en toetsen ----------------------------------------------------------------

    def wheelEvent(self, event: QWheelEvent) -> None:
        self.zoom_stap(event.angleDelta().y() / 120, event.position())

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._beeld is None:
            return
        if event.button() in (Qt.MouseButton.RightButton, Qt.MouseButton.MiddleButton):
            self._pan_vanaf = event.position() - self._pan
            self._rechts_vanaf = event.position()
            return
        if event.button() != Qt.MouseButton.LeftButton:
            return
        punt = self._naar_beeld(event.position())
        if self._tekenvorm is None:
            # Een klik in het gekozen masker pakt het vast om te verplaatsen
            if (index := self._gekozen_masker_op(punt)) is not None:
                self._sleep_vanaf, self._sleep_index = punt, index
                self._sleep_oorspronkelijk = self._maskers[index].punten
            else:
                self._kader_vanaf = self._muis = punt
        elif self._tekenvorm is Vorm.VEELHOEK:
            self._tekenpunten.append(punt)
            self.update()
        else:
            self._tekenpunten = [punt]

    def _gekozen_masker_op(self, punt: Punt) -> int | None:
        """Index van het gekozen masker als `punt` binnen zijn omlijnende rechthoek ligt."""
        for index, masker in enumerate(self._maskers):
            xs, ys = [p[0] for p in masker.punten], [p[1] for p in masker.punten]
            if masker.gekozen and min(xs) <= punt[0] <= max(xs) and min(ys) <= punt[1] <= max(ys):
                return index
        return None

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._pan_vanaf is not None:
            self._pan = event.position() - self._pan_vanaf
            self.update()
        elif self._sleep_vanaf is not None:
            x, y = self._naar_beeld(event.position())
            dx, dy = x - self._sleep_vanaf[0], y - self._sleep_vanaf[1]
            verschoven = tuple((px + dx, py + dy) for px, py in self._sleep_oorspronkelijk)
            self._maskers[self._sleep_index] = self._maskers[self._sleep_index]._replace(
                punten=verschoven
            )
            self.update()
        elif (
            self._tekenvorm is not None or self._kader_vanaf is not None
        ) and self._beeld is not None:
            self._muis = self._naar_beeld(event.position())
            self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        self._pan_vanaf = None
        if (
            event.button() == Qt.MouseButton.RightButton
            and self._rechts_vanaf is not None
            and (event.position() - self._rechts_vanaf).manhattanLength() < KLIK_MARGE
        ):
            self._open_menu(event)
        self._rechts_vanaf = None
        if (
            self._kader_vanaf is not None
            and self._muis
            and event.button() == Qt.MouseButton.LeftButton
        ):
            toevoegen = bool(
                event.modifiers()
                & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.ShiftModifier)
            )
            self.gekozen.emit(*self._kader_vanaf, *self._muis, toevoegen)
            self._kader_vanaf = None
            self.update()
        if self._sleep_vanaf is not None:
            self._sleep_vanaf = None
            nieuw = self._maskers[self._sleep_index].punten
            if nieuw != self._sleep_oorspronkelijk:
                self.verplaatst.emit(nieuw)
        if (
            self._tekenvorm in (Vorm.ELLIPS, Vorm.RECHTHOEK)
            and self._tekenpunten
            and self._muis
            and event.button() == Qt.MouseButton.LeftButton
        ):
            (x1, y1), (x2, y2) = self._tekenpunten[0], self._muis
            if abs(x2 - x1) >= MIN_VORM and abs(y2 - y1) >= MIN_VORM:
                self._tekenpunten.append(self._muis)
                self._rond_af()
            else:
                self.stop_tekenen()

    def _open_menu(self, event: QMouseEvent) -> None:
        """Meldt het masker of (kleinste) kader onder de muis, zodat het menu daarvoor opent."""
        if self._beeld is None or self._tekenvorm is not None:
            return
        x, y = self._naar_beeld(event.position())
        kaders = [
            k for k in self._kaders if k.box.x1 <= x <= k.box.x2 and k.box.y1 <= y <= k.box.y2
        ]
        maskers = [m for m in self._maskers if _omlijning(m.punten).contains(QPointF(x, y))]
        if maskers:
            self.masker_menu.emit(maskers[-1].rij, event.globalPosition().toPoint())
        elif kaders:
            kleinste = min(kaders, key=lambda k: (k.box.x2 - k.box.x1) * (k.box.y2 - k.box.y1))
            self.kader_menu.emit(kleinste.id, event.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        # Dubbelklik sluit een veelhoek (de eerste klik van het paar telde al als punt)
        if event.button() != Qt.MouseButton.LeftButton:
            return
        if self._tekenvorm is None:
            punt = event.position()
            for label, hernoemen, sleutel in self._labels:
                if label.contains(punt):
                    hernoemen.emit(sleutel)
                    return
            self.dubbelgeklikt.emit()
        elif self._tekenvorm is Vorm.VEELHOEK and len(self._tekenpunten) >= 3:
            self._rond_af()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self._tekenvorm is None:
            return super().keyPressEvent(event)
        if event.key() == Qt.Key.Key_Escape:
            self.stop_tekenen()
        elif event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and len(self._tekenpunten) >= 3:
            self._rond_af()
