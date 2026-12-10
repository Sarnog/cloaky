"""Rechterpaneel: analyse-instellingen, de lijst met personen en de exportknop."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cloaky import teksten
from cloaky.kern.blur import Modus
from cloaky.kern.detector import Kwaliteit

PERSOON_ID = Qt.ItemDataRole.UserRole
# Het frame waar een persoon voor het eerst in beeld is, voor "spring naar"
EERSTE_FRAME = Qt.ItemDataRole.UserRole + 1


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
        self._modus = QComboBox()
        self._modus.addItem(teksten.MODUS_GEZICHT, Modus.GEZICHT)
        self._modus.addItem(teksten.MODUS_PERSOON, Modus.PERSOON)
        self._voorvertoning = QCheckBox(teksten.VOORVERTONING)
        self._voorvertoning.setChecked(True)
        self._kaders = QCheckBox(teksten.KADERS)
        self._kaders.setChecked(True)
        self._personen = QListWidget()
        self._personen.setToolTip(teksten.TIP_PERSONEN)
        alles, niets = QPushButton(teksten.KNOP_ALLES), QPushButton(teksten.KNOP_NIETS)
        self._exporteer = QPushButton(teksten.KNOP_EXPORTEREN)
        self._exporteer.setObjectName("primair")

        knoppen = QHBoxLayout()
        knoppen.addWidget(alles)
        knoppen.addWidget(niets)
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
            self._modus,
            self._voorvertoning,
            self._kaders,
            QLabel(teksten.LABEL_PERSONEN),
        ):
            layout.addWidget(widget)
        layout.addWidget(self._personen, stretch=1)
        layout.addLayout(knoppen)
        layout.addWidget(self._exporteer)

        self._camera.currentIndexChanged.connect(self.camera_gekozen)
        self._analyseer.clicked.connect(self.analyseer_gevraagd)
        self._exporteer.clicked.connect(self.exporteer_gevraagd)
        self._modus.currentIndexChanged.connect(self.gewijzigd)
        self._voorvertoning.toggled.connect(self.gewijzigd)
        self._kaders.toggled.connect(self.gewijzigd)
        self._personen.itemChanged.connect(self.gewijzigd)
        self._personen.itemDoubleClicked.connect(
            lambda item: self.spring_naar.emit(item.data(EERSTE_FRAME))
        )
        alles.clicked.connect(lambda: self._zet_alles(Qt.CheckState.Checked))
        niets.clicked.connect(lambda: self._zet_alles(Qt.CheckState.Unchecked))
        self.zet_status(video_open=False, bezig=False, analyse_klaar=False)

    @property
    def interval(self) -> int | None:
        return self._detectie.currentData()  # type: ignore[no-any-return]

    @property
    def kwaliteit(self) -> Kwaliteit:
        return self._model.currentData()  # type: ignore[no-any-return]

    @property
    def modus(self) -> Modus:
        return self._modus.currentData()  # type: ignore[no-any-return]

    @property
    def voorvertoning(self) -> bool:
        return self._voorvertoning.isChecked()

    @property
    def kaders(self) -> bool:
        return self._kaders.isChecked()

    def geselecteerd(self) -> set[int]:
        items = (self._personen.item(r) for r in range(self._personen.count()))
        return {
            item.data(PERSOON_ID) for item in items if item.checkState() == Qt.CheckState.Checked
        }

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
        self, bereiken: dict[int, tuple[int, int]], fps: float, gekozen: set[int] | None = None
    ) -> None:
        """Toont de gevonden personen; standaard aangevinkt (veilig: liever te veel blur)."""
        self._personen.blockSignals(True)
        self._personen.clear()
        for nr, (eerste, laatste) in sorted(bereiken.items()):
            item = QListWidgetItem(
                teksten.PERSOON_REGEL.format(
                    nr=nr, van=_tijd(eerste / fps), tot=_tijd(laatste / fps)
                )
            )
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            aan = gekozen is None or nr in gekozen
            item.setCheckState(Qt.CheckState.Checked if aan else Qt.CheckState.Unchecked)
            item.setData(PERSOON_ID, nr)
            item.setData(EERSTE_FRAME, eerste)
            self._personen.addItem(item)
        self._personen.blockSignals(False)
        self.gewijzigd.emit()

    def leeg(self) -> None:
        self._personen.clear()

    def wissel(self, persoon_id: int) -> None:
        """Vinkt een persoon aan of uit (bv. na een klik in het beeld)."""
        for rij in range(self._personen.count()):
            item = self._personen.item(rij)
            if item.data(PERSOON_ID) == persoon_id:
                aan = item.checkState() == Qt.CheckState.Checked
                item.setCheckState(Qt.CheckState.Unchecked if aan else Qt.CheckState.Checked)

    def zet_status(self, *, video_open: bool, bezig: bool, analyse_klaar: bool) -> None:
        self._camera.setEnabled(not bezig)
        self._analyseer.setEnabled(video_open and not bezig)
        self._exporteer.setEnabled(analyse_klaar and not bezig)

    def _zet_alles(self, staat: Qt.CheckState) -> None:
        # Eén melding aan het eind in plaats van één per persoon
        self._personen.blockSignals(True)
        for rij in range(self._personen.count()):
            self._personen.item(rij).setCheckState(staat)
        self._personen.blockSignals(False)
        self.gewijzigd.emit()
