"""Tijdlijn onder de afspeelbalk: per persoon of voertuig een baan met de stukken in beeld."""

from dataclasses import dataclass

from PySide6.QtCore import QEvent, QRect, QSize, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPixmap
from PySide6.QtWidgets import QFrame, QScrollArea, QWidget

from cloaky.kern.tijdlijn import Stuk
from cloaky.kern.typen import Soort, soort_van

RIJ_HOOGTE = 18
# Zoveel banen zijn zichtbaar zonder scrollen
ZICHTBARE_RIJEN = 5
NAAM_BREEDTE = 110
MARGE = 8
# Dekking (0-255) van de markering van een gekozen rij
SELECTIE_ALFA = 90
# De kleur van de balken per soort; leesbaar op een licht en een donker thema
KLEUREN = {
    Soort.PERSOON: QColor("#4c8dff"),
    Soort.KENTEKEN: QColor("#e0a800"),
    Soort.FIETS: QColor("#2bb673"),
    Soort.MOTOR: QColor("#e0662b"),
    Soort.AUTO: QColor("#9b59b6"),
    Soort.VRACHT: QColor("#8a99a6"),
}


@dataclass(frozen=True)
class Baan:
    """Eén rij van de tijdlijn."""

    id: int
    naam: str
    stukken: list[Stuk]


class _Banen(QWidget):
    """De tekening. De banen staan in een afbeelding die alleen verandert als de gegevens of de
    breedte veranderen; tijdens het afspelen beweegt alleen de streep van het huidige frame."""

    gezocht = Signal(int)
    gekozen = Signal(int)
    hernoemen = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._banen: list[Baan] = []
        self._frames = 1
        self._huidig = 0
        self._gekozen: set[int] = set()
        self._afbeelding: QPixmap | None = None

    def changeEvent(self, event: QEvent) -> None:
        """Bij een themawissel moeten de banen in de nieuwe kleuren opnieuw getekend worden."""
        if event.type() == QEvent.Type.PaletteChange:
            self._afbeelding = None
        super().changeEvent(event)

    # --- gegevens -----------------------------------------------------------------------

    def zet(self, banen: list[Baan], frames: int) -> None:
        self._banen, self._frames = banen, max(frames, 1)
        self.setFixedHeight(max(len(banen), 1) * RIJ_HOOGTE)
        self._afbeelding = None
        self.update()

    def namen(self) -> list[str]:
        return [b.naam for b in self._banen]

    def hernoem(self, namen: dict[int, str]) -> None:
        """Nieuwe namen per id; alleen opnieuw tekenen als er echt iets veranderd is."""
        nieuw = [Baan(b.id, namen.get(b.id, b.naam), b.stukken) for b in self._banen]
        if nieuw != self._banen:
            self._banen, self._afbeelding = nieuw, None
            self.update()

    def zet_selectie(self, ids: set[int]) -> None:
        if ids != self._gekozen:
            self._gekozen, self._afbeelding = ids, None
            self.update()

    def zet_frame(self, frame: int) -> None:
        """Verplaatst de streep; alleen het oude en het nieuwe smalle strookje wordt getekend."""
        oud, self._huidig = self._huidig, frame
        for x in (self._x(oud), self._x(frame)):
            self.update(QRect(x - 2, 0, 5, self.height()))

    # --- tekenen ------------------------------------------------------------------------

    def _plot(self) -> tuple[int, int]:
        """Linkerkant en breedte van het deel waar de tijd op staat."""
        return NAAM_BREEDTE + MARGE, max(self.width() - NAAM_BREEDTE - 2 * MARGE, 1)

    def _x(self, frame: int) -> int:
        links, breedte = self._plot()
        return links + round(frame / self._frames * breedte)

    def _teken_banen(self) -> QPixmap:
        schaal = self.devicePixelRatioF()
        kaart = QPixmap(self.size() * schaal)
        kaart.setDevicePixelRatio(schaal)
        palet = self.palette()
        kaart.fill(palet.base().color())
        painter = QPainter(kaart)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        for rij, baan in enumerate(self._banen):
            vak = QRect(0, rij * RIJ_HOOGTE, self.width(), RIJ_HOOGTE)
            gekozen = baan.id in self._gekozen
            if gekozen:
                # Doorzichtig over de achtergrond: de tekst blijft op licht en donker leesbaar
                markering = palet.highlight().color()
                markering.setAlpha(SELECTIE_ALFA)
                painter.fillRect(vak, markering)
            elif rij % 2:
                painter.fillRect(vak, palet.alternateBase().color())
            kleur = KLEUREN[soort_van(baan.id)]
            for begin, einde in baan.stukken:
                links, rechts = self._x(begin), self._x(einde + 1)
                painter.fillRect(
                    QRect(links, vak.top() + 4, max(rechts - links, 2), RIJ_HOOGTE - 8), kleur
                )
            lettertype = painter.font()
            lettertype.setBold(gekozen)
            painter.setFont(lettertype)
            painter.setPen(palet.text().color())
            painter.drawText(
                QRect(MARGE, vak.top(), NAAM_BREEDTE - MARGE, RIJ_HOOGTE),
                Qt.AlignmentFlag.AlignVCenter,
                painter.fontMetrics().elidedText(
                    baan.naam, Qt.TextElideMode.ElideRight, NAAM_BREEDTE - MARGE
                ),
            )
        painter.end()
        return kaart

    def paintEvent(self, event: QPaintEvent) -> None:
        if (
            self._afbeelding is None
            or self._afbeelding.size() != self.size() * self.devicePixelRatioF()
        ):
            self._afbeelding = self._teken_banen()
        painter = QPainter(self)
        painter.drawPixmap(0, 0, self._afbeelding)
        painter.setPen(self.palette().highlight().color())
        x = self._x(self._huidig)
        painter.drawLine(x, 0, x, self.height())

    # --- muis ---------------------------------------------------------------------------

    def _frame_op(self, x: int) -> int:
        links, breedte = self._plot()
        return min(max(round((x - links) / breedte * self._frames), 0), self._frames - 1)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        """In de balken: spring naar dat moment en kies die baan; op een naam: kies alleen."""
        rij = int(event.position().y()) // RIJ_HOOGTE
        if event.button() != Qt.MouseButton.LeftButton or rij >= len(self._banen):
            return
        self.gekozen.emit(self._banen[rij].id)
        if event.position().x() >= NAAM_BREEDTE:
            self.gezocht.emit(self._frame_op(int(event.position().x())))
        else:
            self.gezocht.emit(self._banen[rij].stukken[0][0])

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Dubbelklik op een naam: die baan hernoemen."""
        rij = int(event.position().y()) // RIJ_HOOGTE
        if (
            event.button() == Qt.MouseButton.LeftButton
            and event.position().x() < NAAM_BREEDTE
            and rij < len(self._banen)
        ):
            self.hernoemen.emit(self._banen[rij].id)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        """Slepen door de balken zoekt mee, net als slepen over de voortgangsbalk."""
        if event.buttons() & Qt.MouseButton.LeftButton and event.position().x() >= NAAM_BREEDTE:
            self.gezocht.emit(self._frame_op(int(event.position().x())))


class Tijdlijn(QScrollArea):
    """De banen in een scrollgebied; verborgen zolang er geen analyse is."""

    gezocht = Signal(int)
    gekozen = Signal(int)
    hernoemen = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self._banen = _Banen()
        self.setWidget(self._banen)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.StyledPanel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._banen.gezocht.connect(self.gezocht)
        self._banen.gekozen.connect(self.gekozen)
        self._banen.hernoemen.connect(self.hernoemen)
        self.hide()

    def sizeHint(self) -> QSize:
        return QSize(0, ZICHTBARE_RIJEN * RIJ_HOOGTE + 2)

    def zet(self, banen: list[Baan], frames: int) -> None:
        """Toont deze banen; zonder banen verdwijnt de tijdlijn."""
        self._banen.zet(banen, frames)
        self.setFixedHeight(min(max(len(banen), 1), ZICHTBARE_RIJEN) * RIJ_HOOGTE + 2)
        self.setVisible(bool(banen))

    def zet_frame(self, frame: int) -> None:
        self._banen.zet_frame(frame)

    def zet_selectie(self, ids: set[int]) -> None:
        self._banen.zet_selectie(ids)

    def hernoem(self, namen: dict[int, str]) -> None:
        self._banen.hernoem(namen)
