"""Rechterpaneel: analyse-instellingen, de lijst met personen en de exportknop."""

from functools import partial

from PySide6.QtCore import Qt, Signal, SignalInstance
from PySide6.QtGui import QFocusEvent
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from cloaky import teksten
from cloaky.gui.soortkeuze import Soortkeuze
from cloaky.kern.analyse import MAX_INTERVAL
from cloaky.kern.blur import Blurkeuze, Modus, Sterkte
from cloaky.kern.detector import Kwaliteit
from cloaky.kern.masker import Vorm
from cloaky.kern.typen import Soort, standaardnaam

# Het frame waar een persoon voor het eerst in beeld is, voor "spring naar"
# Zo laag blijft de lijst met personen minstens, ook als het venster klein is
PERSONEN_MIN_HOOGTE = 110
EERSTE_FRAME = Qt.ItemDataRole.UserRole
PERSOON_ID = Qt.ItemDataRole.UserRole + 1


# Blurmodi in de keuzelijsten (standaard voor iedereen en per persoon)
BLUR_KEUZES = (
    (teksten.BLUR_PERSOON, Modus.PERSOON),
    (teksten.BLUR_GEZICHT, Modus.GEZICHT),
    (teksten.BLUR_GEEN, Modus.GEEN),
)


# Blurkracht in de keuzelijst
STERKTE_KEUZES = (
    (teksten.STERKTE_NORMAAL, Sterkte.NORMAAL),
    (teksten.STERKTE_FIJN, Sterkte.FIJN),
    (teksten.STERKTE_STERK, Sterkte.STERK),
    (teksten.STERKTE_ZWART, Sterkte.ZWART),
)


class _Naamveld(QLineEdit):
    """Invoerveld voor een eigen naam; meldt ook wanneer er in geklikt wordt (rij kiezen)."""

    focus = Signal()

    def __init__(self, naam: str, standaard: str) -> None:
        super().__init__(naam)
        self.setPlaceholderText(standaard)
        self.setToolTip(teksten.TIP_NAAM)

    def focusInEvent(self, event: QFocusEvent) -> None:
        super().focusInEvent(event)
        self.focus.emit()


def _tijd(seconden: float) -> str:
    return f"{int(seconden) // 60}:{int(seconden) % 60:02d}"


class Zijpaneel(QWidget):
    analyseer_gevraagd = Signal()
    exporteer_gevraagd = Signal()
    # Selectie, blurmodus of voorvertoning is gewijzigd: het beeld moet opnieuw getekend worden
    gewijzigd = Signal()
    # Het gekozen rekenapparaat (bv. "GPU.1"), of None voor automatisch
    apparaat_gekozen = Signal(object)
    # De keuze van personen (voor de markering in het beeld) is veranderd
    selectie_gewijzigd = Signal()
    spring_naar = Signal(int)
    # Index van de gekozen camera (alleen bij een Sense-export met meer camera's)
    camera_gekozen = Signal(int)
    # Maskers: een nieuw masker van deze vorm, acties op het gekozen masker en de gekozen rij
    masker_nieuw = Signal(Vorm)
    object_volgen = Signal()
    masker_sleutel = Signal()
    masker_volg = Signal()
    masker_begin = Signal()
    masker_einde = Signal()
    masker_verwijder = Signal()
    masker_blurren = Signal(bool)
    masker_gekozen = Signal(int)
    # De blur van deze persoon wisselt vanaf het huidige frame (aan <-> uit)
    persoon_wissel = Signal(int)
    # Een masker kreeg een andere naam: (rij, naam)
    masker_naam = Signal(int, str)
    # Analyse over een stuk: begin hier, einde hier, of de hele video
    stuk_begin = Signal()
    stuk_einde = Signal()
    stuk_alles = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setFixedWidth(320)
        self._analyseer = QPushButton(teksten.KNOP_ANALYSEREN)
        self._analyseer.setObjectName("primair")
        self._exporteer = QPushButton(teksten.KNOP_EXPORTEREN)
        self._exporteer.setObjectName("primair")
        self._maak_analyse_keuzes()
        self._maak_blur_keuzes()
        self._maak_personenlijst()
        self._maak_maskers()
        self._bouw_indeling()
        self._verbind()
        self.zet_cameras([])
        self.zet_status(video_open=False, bezig=False, analyse_klaar=False)

    def _maak_analyse_keuzes(self) -> None:
        """Camera, detectie, model, rekenapparaat en het bereik van de analyse."""
        self._camera = QComboBox()
        self._camera_label = QLabel(teksten.LABEL_CAMERA)
        self._detectie = QComboBox()
        for naam, interval, maximum in teksten.DETECTIE_KEUZES:
            self._detectie.addItem(naam, (interval, maximum or MAX_INTERVAL))
        self._model = QComboBox()
        self._model.setToolTip(teksten.TIP_MODEL)
        for naam, kwaliteit in (
            (teksten.MODEL_GEMENGD, Kwaliteit.GEMENGD),
            (teksten.MODEL_SNEL, Kwaliteit.SNEL),
            (teksten.MODEL_NAUWKEURIG, Kwaliteit.NAUWKEURIG),
        ):
            self._model.addItem(naam, kwaliteit)
        self._apparaat = QComboBox()
        self._apparaat.setToolTip(teksten.TIP_APPARAAT)
        self._apparaat.addItem(teksten.APPARAAT_AUTOMATISCH, None)
        self._soorten = Soortkeuze()
        # Bereik van een gedeeltelijke analyse: begin, einde en terug naar de hele video
        self._stuk_label = QLabel(teksten.STUK_GEEN)
        self._stuk_knoppen = [
            self._knop(teksten.STUK_BEGIN, self.stuk_begin),
            self._knop(teksten.STUK_EINDE, self.stuk_einde),
            self._knop(teksten.STUK_ALLES, self.stuk_alles),
        ]
        self._stuk_rij = QWidget()
        stuk = QHBoxLayout(self._stuk_rij)
        stuk.setContentsMargins(0, 0, 0, 0)
        for knop in self._stuk_knoppen:
            stuk.addWidget(knop)
        self._stuk_rij.setToolTip(teksten.TIP_STUK)

    def _maak_blur_keuzes(self) -> None:
        """Standaardmodus, sterkte, omkeren en wat er in het beeld getoond wordt."""
        self._standaard = QComboBox()
        self._standaard.setToolTip(teksten.TIP_STANDAARD)
        for naam, modus in BLUR_KEUZES:
            self._standaard.addItem(naam, modus)
        self._sterkte = QComboBox()
        self._sterkte.setToolTip(teksten.TIP_STERKTE)
        for naam, sterkte in STERKTE_KEUZES:
            self._sterkte.addItem(naam, sterkte)
        self._achtergrond = QCheckBox(teksten.ACHTERGROND)
        self._achtergrond.setToolTip(teksten.TIP_ACHTERGROND)
        self._voorvertoning = QCheckBox(teksten.VOORVERTONING)
        self._voorvertoning.setChecked(True)
        self._kaders = QCheckBox(teksten.KADERS)
        self._kaders.setChecked(True)
        self._namen_tonen = QCheckBox(teksten.NAMEN)
        self._namen_tonen.setChecked(True)
        # Persoon-id -> nummer in de lijst (uniek over alle soorten, anders dan het soortnummer)
        self._nummers: dict[int, int] = {}

    def _maak_personenlijst(self) -> None:
        """De lijst van gevonden personen en objecten met blurmodus en naam per rij."""
        self._personen = QListWidget()
        # Per persoon-id de keuzelijst met zijn blurmodus
        self._keuzes: dict[int, QComboBox] = {}
        # Per persoon-id het naamveld
        self._namen: dict[int, _Naamveld] = {}
        self._personen.setToolTip(teksten.TIP_PERSONEN)
        self._personen.setMinimumHeight(PERSONEN_MIN_HOOGTE)
        # Meerdere personen tegelijk kiezen (Ctrl/Shift), net als in het beeld
        self._personen.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self._standaard_knop = QPushButton(teksten.KNOP_STANDAARD)
        self._wissel_knop = QPushButton(teksten.KNOP_WISSEL)
        self._wissel_knop.setToolTip(teksten.TIP_WISSEL)

    def _maak_maskers(self) -> None:
        """De lijst met handmatige maskers en de knoppen om ze te bewerken."""
        self._maskers = QListWidget()
        self._maskers.setToolTip(teksten.TIP_MASKERS)
        self._maskers.setMaximumHeight(84)
        self._object = self._knop(teksten.MASKER_OBJECT, self.object_volgen)
        self._object.setToolTip(teksten.TIP_MASKER_OBJECT)
        self._nieuw = QPushButton(teksten.MASKER_NIEUW)
        menu = QMenu(self._nieuw)
        for vorm in Vorm:
            menu.addAction(teksten.VORMEN[vorm.value], partial(self.masker_nieuw.emit, vorm))
        self._nieuw.setMenu(menu)
        self._masker_knoppen = [
            self._knop(teksten.MASKER_SLEUTEL, self.masker_sleutel),
            self._knop(teksten.MASKER_VOLG, self.masker_volg),
            self._knop(teksten.MASKER_BEGIN, self.masker_begin),
            self._knop(teksten.MASKER_EINDE, self.masker_einde),
            self._knop(teksten.MASKER_VERWIJDER, self.masker_verwijder),
        ]
        self._masker_knoppen[1].setToolTip(teksten.TIP_MASKER_VOLG)
        self._masker_blurren = QCheckBox(teksten.MASKER_BLURREN)

    def _bouw_indeling(self) -> None:
        layout = QVBoxLayout(self)
        for widget in (
            self._camera_label,
            self._camera,
            self._analyseer,
            self._stuk_label,
            self._stuk_rij,
            QLabel(teksten.LABEL_MODEL),
            self._model,
            QLabel(teksten.LABEL_DETECTIE),
            self._detectie,
            QLabel(teksten.LABEL_APPARAAT),
            self._apparaat,
            QLabel(teksten.LABEL_SOORTEN),
            self._soorten,
            QLabel(teksten.LABEL_BLUR),
            self._standaard,
            self._sterkte,
            self._achtergrond,
            self._voorvertoning,
            self._kaders,
            self._namen_tonen,
            QLabel(teksten.LABEL_PERSONEN),
        ):
            layout.addWidget(widget)
        layout.addWidget(self._personen, stretch=1)
        rij = QHBoxLayout()
        rij.addWidget(self._standaard_knop)
        rij.addWidget(self._wissel_knop)
        layout.addLayout(rij)
        layout.addWidget(QLabel(teksten.LABEL_MASKERS))
        layout.addWidget(self._maskers)
        layout.addWidget(self._object)
        # Twee kolommen van gelijke breedte, zodat de tekst op elke knop past
        raster = QGridLayout()
        for nummer, knop in enumerate((self._nieuw, *self._masker_knoppen)):
            raster.addWidget(knop, nummer // 2, nummer % 2)
        layout.addLayout(raster)
        layout.addWidget(self._masker_blurren)
        layout.addWidget(self._exporteer)

    def _verbind(self) -> None:
        """Koppelt de bediening aan de signalen van het paneel."""
        self._apparaat.activated.connect(
            lambda: self.apparaat_gekozen.emit(self._apparaat.currentData())
        )
        self._camera.currentIndexChanged.connect(self.camera_gekozen)
        self._analyseer.clicked.connect(self.analyseer_gevraagd)
        self._exporteer.clicked.connect(self.exporteer_gevraagd)
        self._standaard.currentIndexChanged.connect(self.gewijzigd)
        self._sterkte.currentIndexChanged.connect(self.gewijzigd)
        self._achtergrond.toggled.connect(self.gewijzigd)
        self._voorvertoning.toggled.connect(self.gewijzigd)
        self._soorten.gewijzigd.connect(self.gewijzigd)
        self._kaders.toggled.connect(self.gewijzigd)
        self._namen_tonen.toggled.connect(self.gewijzigd)
        self._personen.itemDoubleClicked.connect(
            lambda item: self.spring_naar.emit(item.data(EERSTE_FRAME))
        )
        self._standaard_knop.clicked.connect(self._alles_standaard)
        self._wissel_knop.clicked.connect(self._wissel_gekozen)
        self._personen.itemSelectionChanged.connect(self.selectie_gewijzigd)
        self._maskers.currentRowChanged.connect(self.masker_gekozen)
        self._masker_blurren.toggled.connect(self.masker_blurren)

    @staticmethod
    def _knop(tekst: str, signaal: SignalInstance) -> QPushButton:
        knop = QPushButton(tekst)
        knop.clicked.connect(signaal)
        return knop

    def vul_maskers(self, regels: list[tuple[str, str, bool]], gekozen: int | None) -> None:
        """Toont de maskers (naam, info, blurren) en kiest er één; de knoppen volgen de keuze."""
        self._maskers.blockSignals(True)
        self._maskers.clear()
        for rij, (naam, info, _) in enumerate(regels):
            item = QListWidgetItem()
            veld = _Naamveld(naam, teksten.MASKER_NAAM.format(nr=rij + 1))
            veld.focus.connect(partial(self._maskers.setCurrentRow, rij))
            veld.editingFinished.connect(partial(self._masker_hernoemd, rij, veld))
            self._rij_in_lijst(self._maskers, item, veld, QLabel(info))
        self._masker_blurren.blockSignals(True)
        if gekozen is not None:
            self._maskers.setCurrentRow(gekozen)
            self._masker_blurren.setChecked(regels[gekozen][2])
        self._masker_blurren.blockSignals(False)
        self._maskers.blockSignals(False)
        for knop in (*self._masker_knoppen, self._masker_blurren):
            knop.setEnabled(gekozen is not None)

    def _masker_hernoemd(self, rij: int, veld: _Naamveld) -> None:
        self.masker_naam.emit(rij, veld.text().strip())

    @staticmethod
    def _rij_in_lijst(lijst: QListWidget, item: QListWidgetItem, *widgets: QWidget) -> None:
        """Zet widgets naast elkaar in één lijstrij; labels laten klikken door naar de lijst."""
        rij = QWidget()
        indeling = QHBoxLayout(rij)
        indeling.setContentsMargins(4, 2, 4, 2)
        for widget in widgets:
            if isinstance(widget, QLabel):
                widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            indeling.addWidget(widget)
        item.setSizeHint(rij.sizeHint())
        lijst.addItem(item)
        lijst.setItemWidget(item, rij)

    @property
    def interval(self) -> tuple[int | None, int]:
        """Vast interval (None = automatisch) en het grootste interval bij automatisch."""
        return self._detectie.currentData()  # type: ignore[no-any-return]

    @property
    def kwaliteit(self) -> Kwaliteit:
        return self._model.currentData()  # type: ignore[no-any-return]

    @property
    def soorten(self) -> frozenset[Soort]:
        return self._soorten.aan()

    @property
    def voorvertoning(self) -> bool:
        return self._voorvertoning.isChecked()

    @property
    def kaders(self) -> bool:
        return self._kaders.isChecked()

    @property
    def namen_tonen(self) -> bool:
        return self._namen_tonen.isChecked()

    def nummer_van(self, persoon_id: int) -> int:
        """Het nummer van het kader van deze persoon (of dit voertuig of kenteken)."""
        return self._nummers[persoon_id]

    def afwijkend(self) -> dict[int, Modus]:
        """Per persoon-id de eigen blurmodus, voor wie niet de standaard volgt."""
        return {
            i: modus
            for i, keuze in self._keuzes.items()
            if (modus := keuze.currentData()) is not None
        }

    def zet_blur(
        self, standaard: Modus, achtergrond: bool, sterkte: Sterkte, soorten: frozenset[Soort]
    ) -> None:
        """Zet de blurkeuzes (bij het openen van een project)."""
        self._soorten.zet(soorten)
        self._standaard.setCurrentIndex(self._standaard.findData(standaard))
        self._achtergrond.setChecked(achtergrond)
        self._sterkte.setCurrentIndex(self._sterkte.findData(sterkte))

    def zet_stuk(self, tekst: str) -> None:
        self._stuk_label.setText(tekst)

    def keuze(self) -> Blurkeuze:
        return Blurkeuze(
            self._standaard.currentData(),
            self.afwijkend(),
            self._achtergrond.isChecked(),
            sterkte=self._sterkte.currentData(),
            soorten=self._soorten.blurren(),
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
        namen: dict[int, str] | None = None,
    ) -> None:
        """Toont de gevonden personen en kentekens: naam, tijdspan en eigen blurmodus."""
        self._personen.blockSignals(True)
        self._personen.clear()
        self._keuzes.clear()
        self._namen.clear()
        self._nummers = {nr: n for n, nr in enumerate(sorted(bereiken), start=1)}
        for nr, (eerste, laatste) in sorted(bereiken.items()):
            item = QListWidgetItem()
            item.setData(EERSTE_FRAME, eerste)
            item.setData(PERSOON_ID, nr)
            veld = _Naamveld((namen or {}).get(nr, ""), standaardnaam(nr))
            veld.focus.connect(partial(self._personen.setCurrentItem, item))
            veld.editingFinished.connect(self.gewijzigd)
            tijdspan = teksten.TIJDSPAN.format(van=_tijd(eerste / fps), tot=_tijd(laatste / fps))
            keuze = QComboBox()
            keuze.addItem(teksten.BLUR_STANDAARD, None)
            for naam, modus in BLUR_KEUZES:
                keuze.addItem(naam, modus)
            keuze.setCurrentIndex(keuze.findData((afwijkend or {}).get(nr)))
            keuze.currentIndexChanged.connect(self.gewijzigd)
            self._rij_in_lijst(
                self._personen,
                item,
                QLabel(teksten.KADER_NUMMER.format(nr=self._nummers[nr])),
                veld,
                QLabel(tijdspan),
                keuze,
            )
            self._keuzes[nr] = keuze
            self._namen[nr] = veld
        self._personen.blockSignals(False)
        self.gewijzigd.emit()

    def namen(self) -> dict[int, str]:
        """De zelf gegeven namen per persoon-id (zonder lege)."""
        return {i: veld.text().strip() for i, veld in self._namen.items() if veld.text().strip()}

    def zet_naam(self, persoon_id: int, naam: str) -> None:
        """Geeft een persoon een naam (leeg: de standaardnaam) en meldt de wijziging."""
        self._namen[persoon_id].setText(naam)
        self.gewijzigd.emit()

    def naam_van(self, persoon_id: int) -> str:
        """De naam van een persoon, of de standaardnaam als er geen is gegeven."""
        if veld := self._namen.get(persoon_id):
            return veld.text().strip() or veld.placeholderText()
        return ""

    def leeg(self) -> None:
        self._personen.clear()
        self._keuzes.clear()
        self._namen.clear()
        self._nummers.clear()
        self.vul_maskers([], None)

    def geselecteerd(self) -> set[int]:
        """De ids van de personen die gekozen zijn (in de lijst of in het beeld)."""
        return {item.data(PERSOON_ID) for item in self._personen.selectedItems()}

    def selecteer(self, ids: set[int], *, wissel: bool = False) -> None:
        """Kiest precies deze personen; met `wissel` komen ze erbij of gaan ze eruit."""
        eerste = None
        for rij in range(self._personen.count()):
            item = self._personen.item(rij)
            geraakt = item.data(PERSOON_ID) in ids
            item.setSelected(item.isSelected() != geraakt if wissel else geraakt)
            if geraakt and eerste is None:
                eerste = item
        if eerste:
            self._personen.scrollToItem(eerste)

    def wissel_selectie(self) -> None:
        """Zet alle gekozen personen op de volgende blurmodus (die van de eerste telt)."""
        keuzes = [self._keuzes[i] for i in sorted(self.geselecteerd())]
        if keuzes:
            volgende = (keuzes[0].currentIndex() + 1) % keuzes[0].count()
            for keuze in keuzes:
                keuze.blockSignals(True)
                keuze.setCurrentIndex(volgende)
                keuze.blockSignals(False)
            # Eén melding aan het eind in plaats van één per persoon
            self.gewijzigd.emit()

    def zet_apparaten(self, apparaten: dict[str, str], gekozen: str | None) -> None:
        """Vult de keuzelijst met de gevonden rekenapparaten en toont het vastgezette."""
        self._apparaat.clear()
        self._apparaat.addItem(teksten.APPARAAT_AUTOMATISCH, None)
        for apparaat, naam in apparaten.items():
            self._apparaat.addItem(f"{apparaat}: {naam}", apparaat)
        # Een vastgezet apparaat dat er niet meer is, valt terug op Automatisch (index 0)
        self._apparaat.setCurrentIndex(max(self._apparaat.findData(gekozen), 0))

    def zet_status(self, *, video_open: bool, bezig: bool, analyse_klaar: bool) -> None:
        self._camera.setEnabled(not bezig)
        self._apparaat.setEnabled(not bezig)
        self._nieuw.setEnabled(video_open and not bezig)
        self._object.setEnabled(video_open and not bezig)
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
