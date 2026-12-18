"""Taalkeuze en vertaalbestanden: elke taal is compleet en kan zonder codewijziging bijkomen."""

import json
import re
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
from PySide6.QtWidgets import QMenu, QMessageBox, QWidget
from pytest import MonkeyPatch
from pytestqt.qtbot import QtBot

from cloaky import taal, teksten
from cloaky.gui.taalmenu import voeg_taalmenu_toe
from cloaky.kern import instellingen

PLAATSHOUDER = re.compile(r"\{(\w+)")


@pytest.fixture(autouse=True)
def _herstel_taal() -> Iterator[None]:
    yield
    taal.zet("nl")


def _plaatshouders(waarde: Any) -> set[str]:
    """Alle {naam}-plaatshouders in een tekst, lijst of woordenboek."""
    if isinstance(waarde, str):
        return set(PLAATSHOUDER.findall(waarde))
    items = (
        waarde.values() if isinstance(waarde, dict) else waarde if isinstance(waarde, list) else ()
    )
    return set().union(*(_plaatshouders(i) for i in items))


def test_eerste_macos_taal_uit_defaults() -> None:
    assert taal._eerste_macos_taal('(\n    "nl-NL",\n    "en-NL"\n)') == "nl-NL"
    assert taal._eerste_macos_taal("(\n    fr\n)") == "fr"
    assert taal._eerste_macos_taal("") == ""


def test_vier_talen_zijn_beschikbaar() -> None:
    assert taal.beschikbaar() == {
        "de": "Deutsch",
        "en": "English",
        "fr": "Français",
        "nl": "Nederlands",
    }


@pytest.mark.parametrize("code", ["de", "en", "fr"])
def test_taal_heeft_dezelfde_sleutels_en_plaatshouders_als_nederlands(code: str) -> None:
    bron = taal.catalogus("nl")
    eigen = taal.catalogus(code)
    assert eigen.keys() == bron.keys()
    for sleutel, waarde in bron.items():
        assert _plaatshouders(eigen[sleutel]) == _plaatshouders(waarde), sleutel


def test_alle_gebruikte_teksten_bestaan() -> None:
    """Elke `teksten.NAAM` in de code staat in nl.json, en elke sleutel wordt ook gebruikt."""
    wortel = Path(str(files("cloaky")))
    code = "".join(p.read_text(encoding="utf-8") for p in wortel.rglob("*.py"))
    gebruikt = set(re.findall(r"teksten\.([A-Z][A-Z_0-9]+)", code))
    sleutels = set(taal.catalogus("nl")) - {taal.NAAM_SLEUTEL}
    assert gebruikt - sleutels == {"APP_NAAM"}
    # TAAL_HERSTART wordt rechtstreeks uit de gekozen (nog niet actieve) taal gelezen
    # WEB (de webteksten) wordt als groep gelezen, zie web/vertaling.py
    assert sleutels - gebruikt == {"TAAL_HERSTART", "WEB"}


def test_teksten_volgen_de_actieve_taal() -> None:
    taal.zet("en")
    assert teksten.MENU_BESTAND == "&File"
    taal.zet("nl")
    assert teksten.MENU_BESTAND == "&Bestand"


def test_naam_versie_en_bron_worden_ingevuld() -> None:
    assert "{" not in teksten.VENSTERTITEL
    assert teksten.APP_NAAM in teksten.OVER_TEKST


def test_onbekende_tekst_geeft_attribute_error() -> None:
    with pytest.raises(AttributeError):
        _ = teksten.BESTAAT_NIET


def test_ontbrekende_sleutel_valt_terug_op_nederlands(
    monkeypatch: MonkeyPatch, tmp_path: Path
) -> None:
    # Een taalmap met een volledig Nederlands en een onvolledig Engels bestand
    (tmp_path / "talen").mkdir()
    nl = taal.catalogus("nl")
    (tmp_path / "talen" / "nl.json").write_text(json.dumps(nl), encoding="utf-8")
    (tmp_path / "talen" / "en.json").write_text(
        json.dumps({"_naam": "Test", "MENU_BESTAND": "&Test", "SOORT_KEUZE": {"AUTO": "Test"}}),
        encoding="utf-8",
    )
    taal.catalogus.cache_clear()
    monkeypatch.setattr(taal, "files", lambda _: tmp_path)
    try:
        assert taal.catalogus("en")["MENU_BESTAND"] == "&Test"
        assert taal.catalogus("en")["MENU_OPENEN"] == nl["MENU_OPENEN"]
        # Een geneste map wordt aangevuld, niet vervangen
        assert taal.catalogus("en")["SOORT_KEUZE"] == {**nl["SOORT_KEUZE"], "AUTO": "Test"}
    finally:
        monkeypatch.undo()
        taal.catalogus.cache_clear()


def test_keuze_volgorde_omgeving_instelling_systeem(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv(taal.OMGEVING, raising=False)
    monkeypatch.setattr(taal, "_systeemtaal", lambda: "fr")
    assert taal.gekozen_taal() == "fr"
    taal.bewaar("de")
    assert taal.gekozen_taal() == "de"
    monkeypatch.setenv(taal.OMGEVING, "en")
    assert taal.gekozen_taal() == "en"


def test_onbekende_taal_valt_terug_op_nederlands(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.delenv(taal.OMGEVING, raising=False)
    monkeypatch.setattr(taal, "_systeemtaal", lambda: "ja")
    instellingen.schrijf(taal.SLEUTEL, "xx")
    assert taal.gekozen_taal() == taal.STANDAARD


def test_taalmenu_toont_alle_talen_en_onthoudt_de_keuze(
    qtbot: QtBot, monkeypatch: MonkeyPatch
) -> None:
    meldingen: list[str] = []
    monkeypatch.setattr(
        QMessageBox, "information", lambda _venster, _titel, tekst, *_: meldingen.append(tekst)
    )
    venster = QWidget()
    qtbot.addWidget(venster)
    menu = QMenu(venster)
    voeg_taalmenu_toe(menu, venster)
    submenu = menu.actions()[0].menu()
    assert isinstance(submenu, QMenu)
    assert [a.text() for a in submenu.actions()] == list(taal.beschikbaar().values())
    next(a for a in submenu.actions() if a.text() == "Deutsch").trigger()
    assert instellingen.lees(taal.SLEUTEL) == "de"
    # De melding staat al in de gekozen taal, ook al draait de app nog in de oude
    assert meldingen == [taal.catalogus("de")["TAAL_HERSTART"]]
