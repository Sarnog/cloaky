"""Zijpaneel: standaardmodus, afwijkende modus per persoon en omkeren."""

from pytestqt.qtbot import QtBot

from cloaky.gui.zijpaneel import Zijpaneel
from cloaky.kern.blur import Modus


def test_standaard_en_afwijkende_modus_per_persoon(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    paneel.vul({1: (0, 50), 2: (10, 80)}, fps=25)
    # Zonder keuzes volgt iedereen de standaard (hele personen)
    assert paneel.keuze().standaard is Modus.PERSOON and paneel.keuze().afwijkend == {}
    # Een klik wisselt door: Standaard > Hele personen > Alleen gezichten > Niet blurren
    for _ in range(3):
        paneel.wissel(2)
    keuze = paneel.keuze()
    assert keuze.afwijkend == {2: Modus.GEEN}
    assert keuze.modus(1, 0) is Modus.PERSOON and keuze.modus(2, 0) is Modus.GEEN
    # Terug naar standaard en de keuzes blijven bewaard bij opnieuw vullen
    paneel.vul({1: (0, 50), 2: (10, 80)}, fps=25, afwijkend={1: Modus.GEZICHT})
    assert paneel.afwijkend() == {1: Modus.GEZICHT}


def test_wisselknop_meldt_gekozen_persoon(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    paneel.vul({4: (0, 50), 7: (10, 80)}, fps=25)
    paneel._personen.setCurrentRow(1)
    with qtbot.waitSignal(paneel.persoon_wissel) as signaal:
        paneel._wissel_gekozen()
    assert signaal.args == [7]


def test_namen_worden_bewaard_en_standaardnaam_blijft_anders(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    paneel.vul({1: (0, 50), 2: (10, 80)}, fps=25, namen={2: "Buurman"})
    assert paneel.namen() == {2: "Buurman"}
    assert paneel.naam_van(1) == "Persoon 1" and paneel.naam_van(2) == "Buurman"
    paneel._namen[1].setText("  Jan ")
    assert paneel.namen() == {1: "Jan", 2: "Buurman"}
