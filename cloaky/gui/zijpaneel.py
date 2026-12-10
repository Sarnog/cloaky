"""Rechterpaneel: analyse-instellingen, de lijst met personen en de exportknop."""

from functools import partial

from PySide6.QtCore import Qt, Signal, SignalInstance
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cloaky import teksten
from cloaky.kern.blur import Blurkeuze, Modus
from cloaky.kern.detector import Kwaliteit
from cloaky.kern.masker import Vorm

# Het frame waar een persoon voor het eerst in beeld is, voor "spring naar"
EERSTE_FRAME = Qt.ItemDataRole.UserRole
PERSOON_ID = Qt.ItemDataRole.UserRole + 1


# Blurmodi in de keuzelijsten (standaard voor iedereen en per persoon)
BLUR_KEUZES = (
    (teksten.BLUR_PERSOON, Modus.PERSOON),
    (teksten.BLUR_GEZICHT, Modus.GEZICHT),
    (teksten.BLUR_GEEN, Modus.GEEN),
)


def _tijd(seconden: float) -> str:
    return f"{int(seconden) // 60}:{int(seconden) % 60:02d}"


class Zijpaneel(QWidget):
    analyseer_gevraagd = Signal()
    exporteer_gevraagd = Signal()
    # Selectie, blurmodus of voorvertoning is gewijzigd: het beeld moet opnieuw getekend worden
    gewijzigd = Signal()
    spring_naar = Signal(int)
    # Index van de gekozen camera (alleen bij een Sense-export met meer camera's)
    camera_gekozen = Signal(int)
    # Maskers: een nieuw masker van deze vorm, acties op het gekozen masker en de gekozen rij
    masker_nieuw = Signal(Vorm)
    masker_sleutel = Signal()
    masker_begin = Signal()
    masker_einde = Signal()
    masker_verwijder = Signal()
    masker_blurren = Signal(bool)
    masker_gekozen = Signal(int)
    # De blur van deze persoon wisselt vanaf het huidige frame (aan <-> uit)
    persoon_wissel = Signal(int)

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(320)
        self._analyseer = QPushButton(teksten.KNOP_ANALYSEREN)
        self._analyseer.setObjectName("primair")
        self._camera = QComboBox()
        self._camera_label = QLabel(teksten.LABEL_CAMERA)
        self._detectie = QComboBox()
        for naam, interval in teksten.DETECTIE_KEUZES:
            self._detectie.addItem(naam, interval)
        self._model = QComboBox()
        self._model.setToolTip(teksten.TIP_MODEL)
        for naam, kwaliteit in (
            (teksten.MODEL_GEMENGD, Kwaliteit.GEMENGD),
            (teksten.MODEL_SNEL, Kwaliteit.SNEL),
            (teksten.MODEL_NAUWKEURIG, Kwaliteit.NAUWKEURIG),
        ):
            self._model.addItem(naam, kwaliteit)
        self._standaard = QComboBox()
        self._standaard.setToolTip(teksten.TIP_STANDAARD)
        for naam, modus in BLUR_KEUZES:
            self._standaard.addItem(naam, modus)
        self._achtergrond = QCheckBox(teksten.ACHTERGROND)
        self._achtergrond.setToolTip(teksten.TIP_ACHTERGROND)
        self._voorvertoning = QCheckBox(teksten.VOORVERTONING)
        self._voorvertoning.setChecked(True)
        self._kaders = QCheckBox(teksten.KADERS)
        self._kaders.setChecked(True)
        self._personen = QListWidget()
        # Per persoon-id de keuzelijst met zijn blurmodus
        self._keuzes: dict[int, QComboBox] = {}
        self._personen.setToolTip(teksten.TIP_PERSONEN)
        standaard_knop = QPushButton(teksten.KNOP_STANDAARD)
        wissel_knop = QPushButton(teksten.KNOP_WISSEL)
        wissel_knop.setToolTip(teksten.TIP_WISSEL)
        self._maskers = QListWidget()
        self._maskers.setToolTip(teksten.TIP_MASKERS)
        self._maskers.setMaximumHeight(84)
        self._nieuw = QPushButton(teksten.MASKER_NIEUW)
        menu = QMenu(self._nieuw)
        for vorm in Vorm:
            menu.addAction(teksten.VORMEN[vorm.value], partial(self.masker_nieuw.emit, vorm))
        self._nieuw.setMenu(menu)
        self._masker_knoppen = [
            self._knop(teksten.MASKER_SLEUTEL, self.masker_sleutel),
            self._knop(teksten.MASKER_BEGIN, self.masker_begin),
            self._knop(teksten.MASKER_EINDE, self.masker_einde),
            self._knop(teksten.MASKER_VERWIJDER, self.masker_verwijder),
        ]
        self._masker_blurren = QCheckBox(teksten.MASKER_BLURREN)
        self._exporteer = QPushButton(teksten.KNOP_EXPORTEREN)
        self._exporteer.setObjectName("primair")

        layout = QVBoxLayout(self)
        for widget in (
            self._camera_label,
            self._camera,
            self._analyseer,
            QLabel(teksten.LABEL_MODEL),
            self._model,
            QLabel(teksten.LABEL_DETECTIE),
            self._detectie,
            QLabel(teksten.LABEL_BLUR),
            self._standaard,
            self._achtergrond,
            self._voorvertoning,
            self._kaders,
            QLabel(teksten.LABEL_PERSONEN),
        ):
            layout.addWidget(widget)
        layout.addWidget(self._personen, stretch=1)
        rij = QHBoxLayout()
        rij.addWidget(standaard_knop)
        rij.addWidget(wissel_knop)
        layout.addLayout(rij)
        layout.addWidget(QLabel(teksten.LABEL_MASKERS))
        layout.addWidget(self._maskers)
        rij = QHBoxLayout()
        for knop in (self._nieuw, *self._masker_knoppen[:1]):
            rij.addWidget(knop)
        layout.addLayout(rij)
        rij = QHBoxLayout()
        for knop in self._masker_knoppen[1:]:
            rij.addWidget(knop)
        layout.addLayout(rij)
        layout.addWidget(self._masker_blurren)
        layout.addWidget(self._exporteer)

        self._camera.currentIndexChanged.connect(self.camera_gekozen)
        self._analyseer.clicked.connect(self.analyseer_gevraagd)
        self._exporteer.clicked.connect(self.exporteer_gevraagd)
        self._standaard.currentIndexChanged.connect(self.gewijzigd)
        self._achtergrond.toggled.connect(self.gewijzigd)
        self._voorvertoning.toggled.connect(self.gewijzigd)
        self._kaders.toggled.connect(self.gewijzigd)
        self._personen.itemDoubleClicked.connect(
            lambda item: self.spring_naar.emit(item.data(EERSTE_FRAME))
        )
        standaard_knop.clicked.connect(self._alles_standaard)
        wissel_knop.clicked.connect(self._wissel_gekozen)
        self._maskers.currentRowChanged.connect(self.masker_gekozen)
        self._masker_blurren.toggled.connect(self.masker_blurren)
        self.zet_cameras([])
        self.zet_status(video_open=False, bezig=False, analyse_klaar=False)

    @staticmethod
    def _knop(tekst: str, signaal: SignalInstance) -> QPushButton:
        knop = QPushButton(tekst)
        knop.clicked.connect(signaal)
        return knop

    def vul_maskers(self, regels: list[tuple[str, bool]], gekozen: int | None) -> None:
        """Toont de maskers (tekst, blurren) en kiest er één; de knoppen volgen de keuze."""
        self._maskers.blockSignals(True)
        self._maskers.clear()
        self._maskers.addItems([tekst for tekst, _ in regels])
        self._masker_blurren.blockSignals(True)
        if gekozen is not None:
            self._maskers.setCurrentRow(gekozen)
            self._masker_blurren.setChecked(regels[gekozen][1])
        self._masker_blurren.blockSignals(False)
        self._maskers.blockSignals(False)
        for knop in (*self._masker_knoppen, self._masker_blurren):
            knop.setEnabled(gekozen is not None)

    @property
    def interval(self) -> int | None:
        return self._detectie.currentData()  # type: ignore[no-any-return]

    @property
    def kwaliteit(self) -> Kwaliteit:
        return self._model.currentData()  # type: ignore[no-any-return]

    @property
    def voorvertoning(self) -> bool:
        return self._voorvertoning.isChecked()

    @property
    def kaders(self) -> bool:
        return self._kaders.isChecked()

    def afwijkend(self) -> dict[int, Modus]:
        """Per persoon-id de eigen blurmodus, voor wie niet de standaard volgt."""
        return {
            i: modus
            for i, keuze in self._keuzes.items()
            if (modus := keuze.currentData()) is not None
        }

    def keuze(self) -> Blurkeuze:
        return Blurkeuze(
            self._standaard.currentData(), self.afwijkend(), self._achtergrond.isChecked()
        )

    def zet_cameras(self, namen: list[str]) -> None:
        """Toont de camera-keuze bij een export met meer camera's, anders verborgen."""
        self._camera.blockSignals(True)
        self._camera.clear()
        self._camera.addItems(namen)
        self._camera.blockSignals(False)
        for widget in (self._camera_label, self._camera):
            widget.setVisible(len(namen) > 1)

    def kies_camera(self, nummer: int) -> None:
        self._camera.blockSignals(True)
        self._camera.setCurrentIndex(nummer)
        self._camera.blockSignals(False)

    def markeer_camera(self, nummer: int, naam: str, geanalyseerd: bool) -> None:
        """Zet een vinkje achter de naam van een camera die al geanalyseerd is."""
        self._camera.setItemText(
            nummer, teksten.CAMERA_KLAAR.format(naam=naam) if geanalyseerd else naam
        )

    def vul(
        self,
        bereiken: dict[int, tuple[int, int]],
        fps: float,
        afwijkend: dict[int, Modus] | None = None,
    ) -> None:
        """Toont de gevonden personen, elk met een keuzelijst voor zijn eigen blurmodus."""
        self._personen.blockSignals(True)
        self._personen.clear()
        self._keuzes.clear()
        for nr, (eerste, laatste) in sorted(bereiken.items()):
            item = QListWidgetItem()
            item.setData(EERSTE_FRAME, eerste)
            item.setData(PERSOON_ID, nr)
            tekst = QLabel(
                teksten.PERSOON_REGEL.format(
                    nr=nr, van=_tijd(eerste / fps), tot=_tijd(laatste / fps)
                )
            )
            # Klikken en dubbelklikken moeten bij de lijst aankomen, niet bij het label
            tekst.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            keuze = QComboBox()
            keuze.addItem(teksten.BLUR_STANDAARD, None)
            for naam, modus in BLUR_KEUZES:
                keuze.addItem(naam, modus)
            keuze.setCurrentIndex(keuze.findData((afwijkend or {}).get(nr)))
            keuze.currentIndexChanged.connect(self.gewijzigd)
            rij = QWidget()
            indeling = QHBoxLayout(rij)
            indeling.setContentsMargins(4, 2, 4, 2)
            indeling.addWidget(tekst, stretch=1)
            indeling.addWidget(keuze)
            item.setSizeHint(rij.sizeHint())
            self._personen.addItem(item)
            self._personen.setItemWidget(item, rij)
            self._keuzes[nr] = keuze
        self._personen.blockSignals(False)
        self.gewijzigd.emit()

    def leeg(self) -> None:
        self._personen.clear()
        self._keuzes.clear()
        self.vul_maskers([], None)

    def wissel(self, persoon_id: int) -> None:
        """Gaat naar de volgende blurmodus van een persoon (bv. na een klik in het beeld)."""
        if keuze := self._keuzes.get(persoon_id):
            keuze.setCurrentIndex((keuze.currentIndex() + 1) % keuze.count())

    def zet_status(self, *, video_open: bool, bezig: bool, analyse_klaar: bool) -> None:
        self._camera.setEnabled(not bezig)
        self._nieuw.setEnabled(video_open and not bezig)
        self._analyseer.setEnabled(video_open and not bezig)
        self._exporteer.setEnabled(analyse_klaar and not bezig)

    def _wissel_gekozen(self) -> None:
        if item := self._personen.currentItem():
            self.persoon_wissel.emit(item.data(PERSOON_ID))

    def _alles_standaard(self) -> None:
        # Eén melding aan het eind in plaats van één per persoon
        for keuze in self._keuzes.values():
            keuze.blockSignals(True)
            keuze.setCurrentIndex(0)
            keuze.blockSignals(False)
        self.gewijzigd.emit()
