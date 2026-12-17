"""Rooktest: het hoofdvenster start met de juiste titel."""

import shutil
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtWidgets import QComboBox, QFileDialog, QInputDialog, QPushButton
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from cloaky import teksten
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.taken import Taken
from cloaky.gui.tijd import lees_tijd
from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.masker import Vorm
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon
from tests.conftest import AANTAL


def test_hoofdvenster_start(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    assert venster.windowTitle() == teksten.VENSTERTITEL


def test_video_openen_vult_afspeelbalk(qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    schuif = venster._balk._schuif
    assert schuif is not None
    assert schuif.maximum() == AANTAL - 1
    assert venster.windowTitle().startswith(video.name)


def test_balk_slepen_pauzeert_afspelen(qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    venster._balk.wissel_afspelen()
    assert venster._balk._timer.isActive()
    # Terugslepen naar het begin mag niet automatisch verder afspelen
    schuif = venster._balk._schuif
    assert schuif is not None
    schuif.setValue(0)
    schuif.setValue(5)
    assert not venster._balk._timer.isActive()
    # Na de korte vertraging springt het beeld naar de laatst gekozen stand
    qtbot.waitUntil(lambda: venster._balk.nummer == 5)
    schuif.setValue(0)
    qtbot.waitUntil(lambda: venster._balk.nummer == 0)
    assert not venster._balk._timer.isActive()


def test_sense_export_toont_alle_camera_s(
    qtbot: QtBot, export: Path, monkeypatch: MonkeyPatch
) -> None:
    # Tweede camera erbij: kopie van de eerste
    eerste = next((export / "Data").glob("Export_*/Store/DivaStore_001"))
    shutil.copytree(eerste, eerste.with_name("DivaStore_002"))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *_: str(export))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open_sense()
    keuze = venster._zijpaneel.findChild(QComboBox)
    assert keuze is not None and keuze.count() == 2
    # Omschakelen laadt de andere camera in het venster
    venster._zijpaneel.camera_gekozen.emit(1)
    assert venster._sessie is venster._sessies[1]
    assert "Camera 2" in venster.windowTitle()


def test_masker_tekenen_wordt_geblurd_en_exporteerbaar(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    assert venster._sessie and not venster._sessie.bewerkt
    # Een getekende rechthoek wordt een masker dat het hele filmpje geldt
    venster._tekendoel = None
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    (masker,) = venster._sessie.maskers
    assert (masker.van, masker.tot) == (0, AANTAL - 1) and venster._sessie.bewerkt
    # Een sleutelframe op frame 5 verplaatst de vorm vanaf daar; begin en einde zijn aan te passen
    venster._balk.nummer = 5
    venster._tekendoel = 0
    venster._getekend(Vorm.RECHTHOEK, ((100.0, 10.0), (150.0, 60.0)))
    assert venster._sessie.maskers[0].punten_op(5)[0] == (100.0, 10.0)
    venster._masker_bereik(van=False)
    assert venster._sessie.maskers[0].tot == 5
    venster._masker_verwijder()
    assert venster._sessie.maskers == [] and not venster._sessie.bewerkt


def test_frame_voor_frame_zoeken_en_snelheid(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._laad([(video, video.name)])
    venster._balk.spring_relatief(3)
    assert venster._balk.nummer == 3
    venster._balk.spring_relatief(-1)
    assert venster._balk.nummer == 2
    # Niet voorbij begin of einde
    venster._balk.spring_relatief(-1000)
    assert venster._balk.nummer == 0
    venster._balk.spring_relatief(1000)
    assert venster._balk.nummer == venster._balk.laatste_frame
    assert "frame" in venster._balk._tijd.text()
    # Acht keer zo snel: de timer blijft op ~30 Hz en er worden frames overgeslagen
    venster._balk._snelheid_schuif.setValue(80)
    venster._balk.wissel_afspelen()
    assert venster._balk._stap > 1 or venster._balk._timer.interval() >= 33
    venster._balk.pauzeer()


def test_tijd_lezen() -> None:
    assert lees_tijd("1:30") == 90
    assert lees_tijd("0:01:05,5") == 65.5
    assert lees_tijd("12") == 12
    assert lees_tijd("abc") is None


def test_project_opslaan_en_heropenen(qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._laad([(video, video.name)])
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    project = video.with_suffix(".cloaky")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(project), ""))
    venster._bewaar_project()
    assert project.exists()

    nieuw = Hoofdvenster()
    qtbot.addWidget(nieuw)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(project), ""))
    nieuw._open_project()
    assert nieuw._sessie is not None
    assert len(nieuw._sessie.maskers) == 1
    assert nieuw._sessie.maskers[0].sleutels[0] == ((10.0, 10.0), (60.0, 60.0))


def test_ongedaan_maken_en_opnieuw_voor_maskers(qtbot: QtBot, video: Path) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._laad([(video, video.name)])
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    assert venster._sessie is not None and len(venster._sessie.maskers) == 1
    venster._stap_terug(-1)
    assert venster._sessie.maskers == []
    venster._stap_terug(1)
    assert len(venster._sessie.maskers) == 1
    # Een nieuwe wijziging na ongedaan maken wist "opnieuw"
    venster._stap_terug(-1)
    venster._masker_nieuw(Vorm.ELLIPS)
    venster._getekend(Vorm.ELLIPS, ((5.0, 5.0), (30.0, 30.0)))
    venster._stap_terug(1)
    assert [m.vorm for m in venster._sessie.maskers] == [Vorm.ELLIPS]


def test_springen_naar_gebeurtenissen_en_stuk_kiezen(qtbot: QtBot, video: Path) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._laad([(video, video.name)])
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    venster._masker_bereik(van=False)
    venster._balk.spring_relatief(5)
    venster._masker_bereik(van=False)
    venster._balk.zoek(0)
    venster._spring_gebeurtenis(1)
    assert venster._balk.nummer == 5
    venster._spring_gebeurtenis(-1)
    assert venster._balk.nummer == 0
    # Stuk kiezen: van frame 5 tot 10
    venster._balk.zoek(5)
    venster._zet_stuk(begin=True)
    venster._balk.zoek(10)
    venster._zet_stuk(begin=False)
    assert venster._sessie is not None and venster._sessie.stuk == (5, 10)
    venster._wis_stuk()
    assert venster._sessie.stuk is None


def test_klaar_export_schrijft_rapport_naast_de_uitvoer(qtbot: QtBot, video: Path) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    doel = video.with_name("uit.mp4")
    venster._klaar_export(str(doel), "libx264", "rapporttekst")
    assert doel.with_suffix(".txt").read_text(encoding="utf-8") == "rapporttekst"


def test_achteruit_afspelen_loopt_terug_en_stopt_bij_begin(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    venster._balk.zoek(8)
    venster._balk.wissel_afspelen(-1)
    assert venster._balk._timer.isActive() and venster._balk._speel_terug.property("pauze")
    qtbot.waitUntil(lambda: not venster._balk._timer.isActive(), timeout=5000)
    # Het begin is bereikt; daarna kan het weer vooruit
    assert venster._balk.nummer == 0
    venster._balk.wissel_afspelen(1)
    qtbot.waitUntil(lambda: venster._balk.nummer >= 2, timeout=5000)
    venster._balk.pauzeer()


def test_kader_trekken_kiest_personen_en_dubbelklik_wisselt_blur(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    punten = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    analyse = Analyse(
        {
            0: {
                1: Persoon(Box(10, 10, 60, 100), punten, 0.9),
                2: Persoon(Box(200, 10, 250, 100), punten, 0.9),
            }
        },
        "CPU",
    )
    venster._analyse_klaar(analyse)
    venster._balk.zoek(0)
    # Een klik in persoon 1; een kader over beide met Ctrl voegt persoon 2 toe
    venster._kies_personen(30, 50, 30, 50, False)
    assert venster._zijpaneel.geselecteerd() == {1}
    venster._kies_personen(0, 0, 320, 240, True)
    assert venster._zijpaneel.geselecteerd() == {2}
    venster._kies_personen(0, 0, 320, 240, False)
    assert venster._zijpaneel.geselecteerd() == {1, 2}
    venster._weergave.dubbelgeklikt.emit()
    assert venster._zijpaneel.afwijkend() == {1: Modus.PERSOON, 2: Modus.PERSOON}
    # Een klik op leeg beeld heft de keuze op
    venster._kies_personen(150, 200, 150, 200, False)
    assert venster._zijpaneel.geselecteerd() == set()


def test_taak_stoppen_toont_knop_en_ruimt_netjes_op(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster.show()
    klaar: list[object] = []

    def taak(voortgang: Callable[[int, int], bool]) -> object:
        # Draait tot de gebruiker stopt; geeft dan None terug zoals de echte taken
        stap = 0
        while voortgang(stap, 1000):
            stap += 1
            time.sleep(0.005)
        return None

    venster._taken.start(taak, "{gedaan}", klaar.append)
    # Ook als er een melding in de statusbalk staat blijven voortgang en knop zichtbaar
    qtbot.waitUntil(lambda: venster._taken._voortgang.maximum() == 1000)
    assert venster._taken._annuleer.isVisible() and venster._taken._voortgang.isVisible()
    venster._taken._annuleer.click()
    assert not venster._taken._annuleer.isEnabled()
    qtbot.waitUntil(lambda: not venster._taken.bezig, timeout=5000)
    assert klaar == [] and not venster._taken._annuleer.isVisible()


def test_snelheid_achteruit_negatief_en_16x_slaat_frames_over(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    balk = venster._balk
    schuif, tekst = balk._snelheid_schuif, balk._snelheid_tekst
    # Het midden is de normale snelheid; rechts vooruit, tot 16x in stappen van 0,1
    assert schuif.value() == 0 and tekst.text() == "1x"
    schuif.setValue(25)
    assert tekst.text() == "2,5x"
    schuif.setValue(160)
    balk.zoek(AANTAL - 1)
    balk.wissel_afspelen(-1)
    # Achteruit gaat de schuif naar links en de tekst is negatief, tot -16x
    assert schuif.value() == -160 and tekst.text() == "-16x"
    assert venster._balk._stap > 1
    qtbot.waitUntil(lambda: not venster._balk._timer.isActive(), timeout=5000)
    # Het eerste frame wordt altijd bereikt, ook als de stap er niet op uitkomt
    assert venster._balk.nummer == 0
    balk.wissel_afspelen(1)
    assert tekst.text() == "16x"
    # De schuif over het midden naar links draait de richting om tijdens het afspelen
    schuif.setValue(-35)
    assert balk._richting == -1 and tekst.text() == "-3,5x"
    balk.pauzeer()


def test_afspeelknoppen_zijn_even_groot(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster.show()
    knoppen = [b for b in venster.findChildren(QPushButton) if b.objectName() == "transport"]
    assert len(knoppen) == 8
    assert len({(k.width(), k.height()) for k in knoppen}) == 1


def test_normale_snelheidsknoppen_spelen_direct_in_hun_eigen_richting(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    balk = venster._balk
    # 1x speelt vooruit, ook als het snel achteruit speelde
    balk.zoek(AANTAL // 2)
    balk.wissel_afspelen(-1)
    balk._snelheid_schuif.setValue(-80)
    assert balk.spelend and balk._richting == -1
    balk._normaal.click()
    assert balk._snelheid_schuif.value() == 0 and balk.spelend and balk._richting == 1
    # -1x speelt achteruit, ook als het vooruit speelde
    balk._normaal_terug.click()
    assert balk._snelheid_schuif.value() == -10 and balk.spelend and balk._richting == -1
    # Gepauzeerd start de knop direct
    balk.pauzeer()
    balk._normaal.click()
    assert balk.spelend and balk._richting == 1
    balk.pauzeer()


def test_voortgangsbalk_heeft_vaste_breedte_zodat_de_melding_vrij_blijft(qtbot: QtBot) -> None:
    from cloaky.gui.taken import VOORTGANG_BREEDTE

    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    balk = venster._taken._voortgang
    # Niet meegroeien met de statusbalk: dan lag hij over de melding (Analyseren: frame ...) heen
    assert balk.minimumWidth() == balk.maximumWidth() == VOORTGANG_BREEDTE


def test_voortgangsbalk_toont_na_het_laden_een_percentage(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    taken = venster._taken
    taken._voortgang.setRange(0, 0)
    taken._voortgang.setFormat(teksten.MODEL_LADEN)
    taken._meld("Analyseren: {gedaan} van {totaal}", 5, 100)
    # Eerste voortgang betekent: model klaar, dus niet meer "Model laden…"
    assert taken._voortgang.format() == "%p%" and taken._voortgang.value() == 5


def test_object_selecteren_start_meteen_het_volgen(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    assert venster._sessie
    gevolgd: list[int] = []
    monkeypatch.setattr(venster, "_masker_volg", lambda: gevolgd.append(1))
    # Een gewoon nieuw masker wordt niet gevolgd; Object selecteren en volgen wel
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    assert gevolgd == []
    venster._zijpaneel.object_volgen.emit()
    venster._getekend(Vorm.RECHTHOEK, ((70.0, 10.0), (120.0, 60.0)))
    assert gevolgd == [1] and len(venster._sessie.maskers) == 2


def test_tweede_taak_naast_een_lopende_wordt_geweigerd(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    starts: list[str] = []
    monkeypatch.setattr(venster._taken, "start", lambda *_: starts.append("start"))
    monkeypatch.setattr(Taken, "bezig", property(lambda _: True))
    venster._masker_volg()
    # Anders blijft de eerste taak ongezien doorlopen, buiten het bereik van Annuleren
    assert starts == [] and venster.statusBar().currentMessage() == teksten.TAAK_BEZIG


def test_kaderlabel_toont_nummer_en_naam_los_van_elkaar(qtbot: QtBot) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    # Een persoon en een auto hebben beide soortnummer 1, maar elk kader een eigen nummer
    paneel = venster._zijpaneel
    paneel.vul({1: (0, 5), 2_000_001: (2, 9)}, 25.0)
    assert [paneel.nummer_van(i) for i in (1, 2_000_001)] == [1, 2]
    assert venster._kaderlabel(2, "Auto 1") == "2 · Auto 1"
    # Namen verbergen laat alleen het nummer over (ook bij een masker)
    paneel._namen_tonen.setChecked(False)
    assert venster._kaderlabel(2, "Auto 1") == "2"
    assert venster._kaderlabel("M1", "Masker 1") == "M1"


def test_naam_wijzigen_vanuit_tijdlijn_en_beeld(
    qtbot: QtBot, video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *_: (str(video), ""))
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._open()
    assert venster._sessie
    venster._zijpaneel.vul({1: (0, 5)}, 25.0)
    antwoord = [("Bakker", True), ("", False)]
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: antwoord.pop(0))
    # Dezelfde route als een dubbelklik op de tijdlijn of op het label in het beeld
    venster._tijdlijn.hernoemen.emit(1)
    assert venster._zijpaneel.naam_van(1) == "Bakker"
    # Annuleren laat de naam staan
    venster._weergave.kader_hernoemen.emit(1)
    assert venster._zijpaneel.naam_van(1) == "Bakker"
    # Een masker hernoemen werkt ook
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    monkeypatch.setattr(QInputDialog, "getText", lambda *_, **__: ("Deur", True))
    venster._weergave.masker_hernoemen.emit(0)
    assert venster._sessie.maskers[0].naam == "Deur"


def test_analyse_wordt_onthouden_bij_opnieuw_openen(qtbot: QtBot, video: Path) -> None:
    venster = Hoofdvenster()
    qtbot.addWidget(venster)
    venster._laad([(video, video.name)])
    venster._masker_nieuw(Vorm.RECHTHOEK)
    venster._getekend(Vorm.RECHTHOEK, ((10.0, 10.0), (60.0, 60.0)))
    venster.close()

    nieuw = Hoofdvenster()
    qtbot.addWidget(nieuw)
    nieuw._laad([(video, video.name)])
    assert nieuw._sessie is not None and len(nieuw._sessie.maskers) == 1
