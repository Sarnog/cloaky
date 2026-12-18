"""De webinterface van begin tot eind: uploaden, bekijken, bewerken, analyseren en exporteren."""

import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from starlette.testclient import TestClient

from cloaky.kern.analyse import Analyse
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon
from cloaky.web import werkruimte
from cloaky.web.api import maak_app
from cloaky.web.werkruimte import Werkruimte

TOKEN = "test-token"
VORM = {"vorm": "rechthoek", "van": 0, "tot": 19, "blurren": True, "naam": ""}


def _persoon() -> Persoon:
    return Persoon(Box(100, 80, 200, 200), np.zeros((AANTAL_PUNTEN, 3), np.float32), 0.9)


def _analyse(*_: object, **__: object) -> Analyse:
    return Analyse({f: {1: _persoon()} for f in range(5, 15)}, "test")


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # Geen echte modellen: de analyse zelf wordt in test_analyse.py getest
    monkeypatch.setattr(werkruimte, "analyseer", _analyse)
    monkeypatch.setattr(werkruimte, "gedeelde_detector", lambda _: None)
    monkeypatch.setattr(werkruimte, "extra_detectors", lambda _: [])
    app = maak_app(Werkruimte(tmp_path / "data"), TOKEN)
    return TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})


@pytest.fixture
def open_video(client: TestClient, video: Path) -> dict[str, Any]:
    assert client.put("/api/invoer/test.mp4", content=video.read_bytes()).status_code == 201
    antwoord = client.post("/api/video", json={"naam": "test.mp4"})
    assert antwoord.status_code == 200
    info: dict[str, Any] = antwoord.json()
    return info


def _wacht(client: TestClient) -> dict[str, Any]:
    """Wacht tot de lopende taak klaar is en geeft hem terug."""
    for _ in range(400):
        taak: dict[str, Any] = client.get("/api/taak").json()
        if taak["status"] != "bezig":
            return taak
        time.sleep(0.05)
    raise AssertionError("taak niet klaar")


def _jpeg(antwoord: Any) -> np.ndarray:
    beeld = cv2.imdecode(np.frombuffer(antwoord.content, np.uint8), cv2.IMREAD_COLOR)
    assert beeld is not None
    return np.asarray(beeld)


def test_pagina_en_teksten_zijn_er(client: TestClient) -> None:
    assert "Cloaky" in client.get("/").text
    teksten = client.get("/api/teksten?taal=en").json()
    assert teksten["analyseer"] == "Analyse video" and "KENTEKEN" in teksten["soort_keuze"]
    # Een onbekende taal valt terug op die van de server
    assert client.get("/api/teksten?taal=xx").json()["analyseer"]
    assert client.get("/api/talen").json()["talen"]["de"] == "Deutsch"


def test_geen_video_geopend(client: TestClient) -> None:
    assert client.get("/api/video").json() is None
    assert client.get("/api/video/frame/0.jpg").status_code == 404
    assert client.post("/api/video", json={"naam": "bestaat-niet.mp4"}).status_code == 404


def test_upload_openen_en_frame_tonen(client: TestClient, open_video: dict[str, Any]) -> None:
    assert [b["naam"] for b in client.get("/api/invoer").json()] == ["test.mp4"]
    assert (open_video["breedte"], open_video["hoogte"], open_video["aantal"]) == (320, 240, 20)
    assert _jpeg(client.get("/api/video/frame/3.jpg")).shape[:2] == (240, 320)
    assert _jpeg(client.get("/api/video/frame/3.jpg?breedte=160")).shape[:2] == (120, 160)
    assert client.get("/api/video/frame/99.jpg").status_code == 404
    # Frames achter elkaar (afspelen) en terugspringen geven elk het juiste beeld
    wit = [
        _jpeg(client.get(f"/api/video/frame/{n}.jpg"))[120, 30 + n * 10].mean()
        for n in (4, 5, 6, 2)
    ]
    assert all(w > 200 for w in wit)


def test_ongeldige_upload_en_video(client: TestClient) -> None:
    geweigerd = client.put("/api/invoer/virus.exe", content=b"x")
    # De server stuurt de sleutel van de tekst; de pagina vertaalt hem
    assert (geweigerd.status_code, geweigerd.json()["fout"]) == (400, "fout_naam")
    assert client.put("/api/invoer/kapot.mp4", content=b"geen video").status_code == 201
    assert client.post("/api/video", json={"naam": "kapot.mp4"}).status_code == 422
    assert client.put("/api/invoer/kapot.mp4", content=b"x").status_code == 409
    assert client.delete("/api/invoer/kapot.mp4").status_code == 204


def test_masker_komt_in_het_voorbeeld_en_blijft_bewaard(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    masker = {**VORM, "sleutels": {"0": [[10, 90], [320, 150]]}}
    assert (
        client.put("/api/video/maskers", json=[masker]).json()["maskers"][0]["vorm"] == "rechthoek"
    )
    kaders = client.get("/api/video/frame/5/kaders").json()["maskers"]
    assert kaders[0]["index"] == 0 and kaders[0]["punten"] == [[10, 90], [320, 150]]
    ongeblurd = _jpeg(client.get("/api/video/frame/5.jpg"))
    geblurd = _jpeg(client.get("/api/video/frame/5.jpg?blur=1"))
    assert not np.array_equal(ongeblurd, geblurd)
    # Een nieuwe sessie (bv. na een herstart van de server) vindt het masker terug
    client.app.state.werkruimte.sluit()  # type: ignore[attr-defined]
    assert len(client.post("/api/video", json={"naam": "test.mp4"}).json()["maskers"]) == 1


def test_onbruikbare_maskers_worden_geweigerd(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    assert client.put("/api/video/maskers", json=[{**VORM, "sleutels": {}}]).status_code == 400
    assert client.put("/api/video/maskers", json=[{"vorm": "driehoek"}]).status_code == 400
    assert client.put("/api/video/maskers", content=b"geen json").status_code == 400


def test_keuzes_per_persoon_en_algemeen(client: TestClient, open_video: dict[str, Any]) -> None:
    _start_analyse(client)
    info = client.patch(
        "/api/video/keuze",
        json={
            "standaard": "gezicht",
            "sterkte": "STERK",
            "soorten": ["AUTO"],
            "afwijkend": {"1": "geen"},
            "namen": {"1": " Jan "},
        },
    ).json()
    assert (info["standaard"], info["sterkte"], info["soorten"]) == ("gezicht", "STERK", ["AUTO"])
    assert (info["personen"][0]["modus"], info["personen"][0]["naam"]) == ("geen", "Jan")
    # Een lege waarde zet de keuze terug naar standaard
    info = client.patch(
        "/api/video/keuze", json={"afwijkend": {"1": ""}, "namen": {"1": ""}}
    ).json()
    assert (info["personen"][0]["naam"], info["personen"][0]["nr"]) == ("", 1)
    assert client.patch("/api/video/keuze", json={"standaard": "onzin"}).status_code == 400
    assert client.patch("/api/video/keuze", json={"soorten": ["ONZIN"]}).status_code == 400


def _start_analyse(client: TestClient) -> dict[str, Any]:
    assert client.post("/api/taak/analyse", json={"kwaliteit": "snel"}).status_code == 202
    taak = _wacht(client)
    assert taak["status"] == "klaar"
    return taak


def test_instellingen_van_het_project_komen_terug(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    _start_analyse(client)
    client.patch("/api/video/keuze", json={"achtergrond": True, "soorten": ["AUTO"]})
    client.app.state.werkruimte.sluit()  # type: ignore[attr-defined]
    info = client.post("/api/video", json={"naam": "test.mp4"}).json()
    assert (info["achtergrond"], info["soorten"]) == (True, ["AUTO"])


def test_export_van_twee_video_s_met_dezelfde_naam_botst_niet(tmp_path: Path) -> None:
    ruimte = Werkruimte(tmp_path)
    for naam in ("clip.mp4", "clip.mkv", "andere.mp4"):
        (ruimte.invoer.pad / naam).touch()
    uitvoer = {
        n: ruimte.uitvoernaam(ruimte.invoer.pad / n) for n in ("clip.mp4", "clip.mkv", "andere.mp4")
    }
    assert uitvoer["clip.mp4"] != uitvoer["clip.mkv"]
    assert uitvoer["andere.mp4"].startswith("andere")
    assert "mp4" in uitvoer["clip.mp4"].split(".")[0]


def test_analyse_export_en_download(client: TestClient, open_video: dict[str, Any]) -> None:
    assert client.post("/api/taak/export").status_code == 400  # nog niets te exporteren
    _start_analyse(client)
    info = client.get("/api/video").json()
    assert [(p["id"], p["van"], p["tot"]) for p in info["personen"]] == [(1, 5, 14)]
    assert client.get("/api/video/frame/7/kaders").json()["personen"][0]["id"] == 1
    assert client.get("/api/video/frame/2/kaders").json()["personen"] == []
    # Een persoon op "niet blurren" is een waarschuwing waard voor het exporteren
    client.patch("/api/video/keuze", json={"afwijkend": {"1": "geen"}})
    assert client.get("/api/video/controle").json() == [{"id": 1, "frame": 5, "reden": "ongeblurd"}]
    client.patch("/api/video/keuze", json={"afwijkend": {"1": ""}})
    assert client.post("/api/taak/export").status_code == 202
    taak = _wacht(client)
    assert (taak["status"], taak["uitkomst"]) == ("klaar", "test_geblurd.mp4")
    uitvoer = {b["naam"] for b in client.get("/api/uitvoer").json()}
    assert uitvoer == {"test_geblurd.mp4", "test_geblurd.txt"}
    assert b"ftyp" in client.get("/api/uitvoer/test_geblurd.mp4").content[:16]
    assert "Persoon 1" in client.get("/api/uitvoer/test_geblurd.txt").text
    assert client.delete("/api/uitvoer/test_geblurd.mp4").status_code == 204


def test_een_taak_tegelijk_en_annuleren(
    client: TestClient, open_video: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    gestart = threading.Event()

    def traag(
        _pad: Path, _d: object, _i: object, voortgang: Callable[[int, int], bool], *_: object
    ) -> None:
        gestart.set()
        while voortgang(1, 10):
            time.sleep(0.01)

    monkeypatch.setattr(werkruimte, "analyseer", traag)
    assert client.post("/api/taak/analyse", json={"kwaliteit": "snel"}).status_code == 202
    assert gestart.wait(5)
    # Tijdens een taak mag er niets nieuws starten, openen of verwijderd worden
    assert client.post("/api/taak/analyse", json={"kwaliteit": "snel"}).status_code == 409
    assert client.post("/api/video", json={"naam": "test.mp4"}).status_code == 409
    assert client.delete("/api/invoer/test.mp4").status_code == 409
    assert client.get("/api/taak").json()["gedaan"] == 1
    assert client.delete("/api/taak").status_code == 202
    assert _wacht(client)["status"] == "geannuleerd"


def test_mislukte_taak_meldt_de_fout(
    client: TestClient, open_video: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def stuk(*_: object) -> None:
        raise RuntimeError("model ontbreekt")

    monkeypatch.setattr(werkruimte, "analyseer", stuk)
    client.post("/api/taak/analyse", json={"kwaliteit": "snel"})
    taak = _wacht(client)
    assert (taak["status"], taak["uitkomst"]) == ("mislukt", "model ontbreekt")
    assert client.post("/api/taak/analyse", json={"kwaliteit": "onzin"}).status_code == 400
