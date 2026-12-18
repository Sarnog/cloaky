"""Taalkeuze in het menu: wordt onthouden en geldt vanaf de volgende start."""

from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QMessageBox, QWidget

from cloaky import taal, teksten


def _kies(code: str, venster: QWidget) -> None:
    """Bewaart de keuze en meldt, in de gekozen taal, dat Cloaky opnieuw gestart moet worden."""
    taal.bewaar(code)
    QMessageBox.information(
        venster,
        teksten.APP_NAAM,
        taal.catalogus(code)["TAAL_HERSTART"],
        QMessageBox.StandardButton.Ok,
    )


def voeg_taalmenu_toe(menu: QMenu, venster: QWidget) -> None:
    """Een submenu met alle talen (elk in zijn eigen naam), waarvan er één is aangevinkt."""
    submenu = menu.addMenu(teksten.MENU_TAAL)
    keuzes = QActionGroup(submenu)
    huidig = taal.gekozen_taal()
    for code, naam in taal.beschikbaar().items():
        actie = submenu.addAction(naam)
        actie.setCheckable(True)
        actie.setChecked(code == huidig)
        actie.triggered.connect(lambda _=False, c=code: _kies(c, venster))
        keuzes.addAction(actie)
