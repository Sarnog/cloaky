"""Kleurenthema: licht, donker of automatisch (zoals het systeem), onthouden tussen sessies.

Alle widgets en eigen tekenwerk lezen hun kleuren uit het palet van Qt; het thema zet alleen het
kleurenschema van de app, dus een wissel werkt direct en zonder herstart.
"""

from enum import Enum

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtGui import QActionGroup, QGuiApplication
from PySide6.QtWidgets import QApplication, QMenu

from cloaky import teksten
from cloaky.kern.logboek import datamap

SLEUTEL = "thema"


class Thema(Enum):
    # Unknown laat Qt het schema van het systeem volgen
    AUTOMATISCH = Qt.ColorScheme.Unknown
    LICHT = Qt.ColorScheme.Light
    DONKER = Qt.ColorScheme.Dark


def _instellingen() -> QSettings:
    """Het instellingenbestand staat in de datamap van de gebruiker, nooit in de installatiemap."""
    return QSettings(str(datamap() / "instellingen.ini"), QSettings.Format.IniFormat)


def opgeslagen_thema() -> Thema:
    naam = str(_instellingen().value(SLEUTEL, Thema.AUTOMATISCH.name))
    return Thema.__members__.get(naam, Thema.AUTOMATISCH)


def herlaad_stijl() -> None:
    """Laat de stylesheet de widgets opnieuw opmaken, anders houden ze het oude palet vast."""
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    app.setStyleSheet(app.styleSheet())


def start_thema() -> None:
    """Past het opgeslagen thema toe en volgt voortaan elke wissel van kleurenschema, ook die
    van het systeem zelf bij 'Automatisch'."""
    zet_thema(opgeslagen_thema())
    # Pas ná de wissel, zodra Qt het nieuwe palet heeft doorgegeven
    QGuiApplication.styleHints().colorSchemeChanged.connect(
        lambda: QTimer.singleShot(0, herlaad_stijl)
    )


def zet_thema(thema: Thema) -> None:
    """Past het thema direct toe op de hele app."""
    QGuiApplication.styleHints().setColorScheme(thema.value)


def _kies(thema: Thema) -> None:
    zet_thema(thema)
    datamap().mkdir(parents=True, exist_ok=True)
    _instellingen().setValue(SLEUTEL, thema.name)


def voeg_themamenu_toe(menu: QMenu) -> None:
    """Een submenu met de drie thema's, waarvan er één is aangevinkt."""
    submenu = menu.addMenu(teksten.MENU_THEMA)
    keuzes = QActionGroup(submenu)
    huidig = opgeslagen_thema()
    for thema in Thema:
        actie = submenu.addAction(teksten.THEMA_NAMEN[thema.name])
        actie.setCheckable(True)
        actie.setChecked(thema is huidig)
        actie.triggered.connect(lambda _=False, t=thema: _kies(t))
        keuzes.addAction(actie)
