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
    paneel.selecteer({2})
    for _ in range(3):
        paneel.wissel_selectie()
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


def test_selectie_kiest_wisselt_en_wist_meerdere_personen(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    paneel.vul({1: (0, 50), 2: (10, 80), 3: (20, 90)}, fps=25)
    paneel.selecteer({1, 3})
    assert paneel.geselecteerd() == {1, 3}
    # Met `wissel` komt 2 erbij en gaat 1 eruit
    paneel.selecteer({1, 2}, wissel=True)
    assert paneel.geselecteerd() == {2, 3}
    # De blurmodus van de hele keuze wisselt in één keer
    paneel.wissel_selectie()
    assert paneel.afwijkend() == {2: Modus.PERSOON, 3: Modus.PERSOON}
    paneel.selecteer(set())
    assert paneel.geselecteerd() == set()


def test_rekenapparaat_keuze_vult_zich_en_meldt_de_keuze(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    paneel.zet_apparaten({"CPU": "Intel i5", "GPU.0": "Iris Xe", "GPU.1": "Arc"}, "GPU.1")
    keuze = paneel._apparaat
    assert keuze.count() == 4 and keuze.currentData() == "GPU.1"
    # Een apparaat dat er niet meer is: terug op Automatisch
    paneel.zet_apparaten({"CPU": "Intel i5"}, "GPU.1")
    assert keuze.currentData() is None
    with qtbot.waitSignal(paneel.apparaat_gekozen) as signaal:
        keuze.setCurrentIndex(1)
        keuze.activated.emit(1)
    assert signaal.args == ["CPU"]


def test_soorten_zijn_apart_in_te_stellen(qtbot: QtBot) -> None:
    from cloaky.kern.typen import Soort

    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    # Standaard: personen en kentekens; elke andere soort zet je zelf aan
    assert paneel.soorten == {Soort.PERSOON, Soort.KENTEKEN}
    paneel.zet_blur(Modus.PERSOON, False, paneel.keuze().sterkte, frozenset({Soort.FIETS}))
    assert paneel.soorten == {Soort.PERSOON, Soort.FIETS}
    assert paneel.keuze().soorten[Soort.FIETS] and not paneel.keuze().soorten[Soort.AUTO]


def test_soortvinkje_ververst_het_beeld(qtbot: QtBot) -> None:
    paneel = Zijpaneel()
    qtbot.addWidget(paneel)
    with qtbot.waitSignal(paneel.gewijzigd):
        paneel._soorten._vinkjes[next(iter(paneel._soorten._vinkjes))].toggle()
