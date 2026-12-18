"""Thema: kiezen via het menu, onthouden buiten de installatiemap en direct toepassen."""

from importlib.resources import files

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QPushButton
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from cloaky import teksten
from cloaky.gui import thema
from cloaky.gui.afspeelbalk import THEMAKNOP
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.thema import Thema, opgeslagen_thema
from cloaky.kern import instellingen
from cloaky.kern.logboek import datamap


def _venster(qtbot: QtBot) -> Hoofdvenster:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    return venster


def _themamenu(venster: Hoofdvenster) -> QMenu:
    menu = next(a for a in venster.menuBar().actions() if a.text() == teksten.MENU_BEELD).menu()
    assert isinstance(menu, QMenu)
    submenu = next(a for a in menu.actions() if a.text() == teksten.MENU_THEMA).menu()
    assert isinstance(submenu, QMenu)
    return submenu


def _kies(venster: Hoofdvenster, keuze: Thema) -> None:
    submenu = _themamenu(venster)
    next(a for a in submenu.actions() if a.text() == teksten.THEMA_NAMEN[keuze.name]).trigger()


def test_standaard_is_automatisch() -> None:
    assert opgeslagen_thema() is Thema.AUTOMATISCH


def test_kiezen_zet_het_kleurenschema_en_onthoudt_de_keuze(
    qtbot: QtBot, monkeypatch: MonkeyPatch
) -> None:
    gezet: list[Qt.ColorScheme] = []
    # Het offscreen-platform van de tests kent geen kleurenschema's: we controleren de aanroep
    monkeypatch.setattr(thema, "zet_thema", lambda t: gezet.append(t.value))
    venster = _venster(qtbot)
    _kies(venster, Thema.DONKER)
    assert gezet == [Qt.ColorScheme.Dark]
    assert opgeslagen_thema() is Thema.DONKER
    assert (datamap() / "instellingen.ini").exists()
    _kies(venster, Thema.AUTOMATISCH)
    assert gezet[-1] == Qt.ColorScheme.Unknown
    assert opgeslagen_thema() is Thema.AUTOMATISCH


def test_onbekende_bewaarde_waarde_valt_terug_op_automatisch() -> None:
    instellingen.schrijf(thema.SLEUTEL, "paars")
    assert opgeslagen_thema() is Thema.AUTOMATISCH


def test_menu_vinkt_het_opgeslagen_thema_aan(qtbot: QtBot, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(thema, "zet_thema", lambda _: None)
    _kies(_venster(qtbot), Thema.DONKER)
    submenu = _themamenu(_venster(qtbot))
    assert [a.isChecked() for a in submenu.actions()] == [False, False, True]


def test_pictogrammen_en_tijdlijn_volgen_een_palietwissel(qtbot: QtBot) -> None:
    venster = _venster(qtbot)
    # Verborgen widgets krijgen een nieuw palet pas zodra ze getoond worden
    venster.show()
    QApplication.processEvents()
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    knop = next(k for k in venster._balk.findChildren(QPushButton) if k.property(THEMAKNOP))
    voor = knop.icon().pixmap(22, 22).toImage()
    banen = venster._tijdlijn._banen
    banen._afbeelding = QPixmap(1, 1)
    oud = app.palette()
    donker = QPalette(oud)
    donker.setColor(QPalette.ColorRole.ButtonText, Qt.GlobalColor.white)
    app.setPalette(donker)
    thema.herlaad_stijl()
    app.processEvents()
    try:
        assert knop.icon().pixmap(22, 22).toImage() != voor
        assert banen._afbeelding is None
    finally:
        app.setPalette(oud)


def test_widgets_met_stylesheet_nemen_na_herladen_het_nieuwe_palet_over(qtbot: QtBot) -> None:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    oud = app.palette()
    app.setStyleSheet(files("cloaky.gui").joinpath("thema.qss").read_text(encoding="utf-8"))
    venster = _venster(qtbot)
    venster.show()
    app.processEvents()
    donker = QPalette(oud)
    donker.setColor(QPalette.ColorRole.Window, QColor("#202020"))
    try:
        app.setPalette(donker)
        thema.herlaad_stijl()
        app.processEvents()
        assert venster._zijpaneel.palette().window().color() == QColor("#202020")
    finally:
        app.setStyleSheet("")
        app.setPalette(oud)
