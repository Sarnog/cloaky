"""De webinterface van begin tot eind: uploaden, bekijken, bewerken, analyseren en exporteren."""

import io
import shutil
import threading
import time
import zipfile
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


def _masker(client: TestClient, actie: str, **data: Any) -> Any:
    return client.post(f"/api/video/masker/{actie}", json=data)


def test_masker_komt_in_het_voorbeeld_en_blijft_bewaard(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    nieuw = _masker(client, "nieuw", vorm="rechthoek", frame=0, punten=[[10, 90], [320, 150]])
    assert nieuw.json()["maskers"][0]["vorm"] == "rechthoek"
    kaders = client.get("/api/video/frame/5/kaders").json()["maskers"]
    assert kaders[0]["index"] == 0 and kaders[0]["punten"] == [[10, 90], [320, 150]]
    ongeblurd = _jpeg(client.get("/api/video/frame/5.jpg"))
    geblurd = _jpeg(client.get("/api/video/frame/5.jpg?blur=1"))
    assert not np.array_equal(ongeblurd, geblurd)
    # Een nieuwe sessie (bv. na een herstart van de server) vindt het masker terug
    client.app.state.werkruimte.sluit()  # type: ignore[attr-defined]
    assert len(client.post("/api/video", json={"naam": "test.mp4"}).json()["maskers"]) == 1


def test_masker_bewerken_met_sleutelframes_veelhoek_en_ongedaan_maken(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    _masker(client, "nieuw", vorm="veelhoek", frame=2, punten=[[0, 0], [50, 0], [50, 50]])
    # Een sleutelframe verderop: ertussen schuift de vorm mee
    _masker(client, "sleutel", index=0, frame=12, punten=[[100, 0], [150, 0], [150, 50]])
    assert client.get("/api/video/frame/7/kaders").json()["maskers"][0]["punten"][0] == [50, 0]
    info = _masker(client, "bereik", index=0, frame=5, begin=True).json()
    assert (info["maskers"][0]["van"], info["maskers"][0]["tot"]) == (5, 19)
    info = _masker(client, "wijzig", index=0, naam=" Poort ", blurren=False).json()
    assert (info["maskers"][0]["naam"], info["maskers"][0]["blurren"]) == ("Poort", False)
    # Elke stap is ongedaan te maken, en opnieuw
    assert client.post("/api/video/ongedaan", json={"stap": -1}).json()["maskers"][0]["blurren"]
    assert (
        client.post("/api/video/ongedaan", json={"stap": 1}).json()["maskers"][0]["naam"] == "Poort"
    )
    for _ in range(3):
        info = client.post("/api/video/ongedaan", json={"stap": -1}).json()
    assert len(info["maskers"][0]["sleutels"]) == 1
    assert client.post("/api/video/ongedaan", json={"stap": -1}).json()["maskers"] == []
    # Een nieuwe wijziging na ongedaan maken wist wat nog opnieuw kon
    _masker(client, "nieuw", vorm="ellips", frame=0, punten=[[0, 0], [9, 9]])
    assert (
        client.post("/api/video/ongedaan", json={"stap": 1}).json()["maskers"][0]["vorm"]
        == "ellips"
    )
    assert _masker(client, "verwijder", index=0).json()["maskers"] == []


def test_onbruikbare_maskeracties_worden_geweigerd(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    for actie, data in (
        ("nieuw", {"vorm": "driehoek", "frame": 0, "punten": []}),
        ("nieuw", {"vorm": "rechthoek", "frame": 0, "punten": [[1, 1]]}),
        ("nieuw", {"vorm": "veelhoek", "frame": 0, "punten": [[1, 1], [2, 2]]}),
        ("nieuw", {"vorm": "ellips", "frame": 99, "punten": [[1, 1], [2, 2]]}),
        ("sleutel", {"index": 3, "frame": 0, "punten": [[1, 1], [2, 2]]}),
        ("verwijder", {"index": 0}),
        ("onbekend", {}),
    ):
        assert _masker(client, actie, **data).status_code == 400, (actie, data)
    assert client.post("/api/video/masker/nieuw", content=b"geen json").status_code == 400


def test_blur_wisselen_vanaf_een_frame(client: TestClient, open_video: dict[str, Any]) -> None:
    _start_analyse(client)
    ongeblurd = client.get("/api/video/frame/8.jpg?blur=1").content
    assert client.post("/api/video/wissel", json={"id": 1, "frame": 8}).status_code == 200
    assert client.get("/api/video/frame/8.jpg?blur=1").content != ongeblurd
    # Nog een keer op hetzelfde frame maakt het ongedaan
    client.post("/api/video/wissel", json={"id": 1, "frame": 8})
    assert client.get("/api/video/frame/8.jpg?blur=1").content == ongeblurd


def test_analyse_van_een_stuk_en_project_meenemen(
    client: TestClient, open_video: dict[str, Any]
) -> None:
    assert (
        client.post("/api/taak/analyse", json={"kwaliteit": "snel", "stuk": [0, 99]}).status_code
        == 400
    )
    assert (
        client.post("/api/taak/analyse", json={"kwaliteit": "snel", "stuk": [4, 10]}).status_code
        == 202
    )
    assert _wacht(client)["status"] == "klaar"
    info = client.get("/api/video").json()
    assert info["geanalyseerd"] and info["personen"][0]["stukken"]
    project = client.get("/api/video/project").content
    client.patch("/api/video/keuze", json={"namen": {"1": "Piet"}})
    # Het projectbestand zet het werk van toen terug, ook op een andere video-instantie
    assert client.put("/api/video/project", content=project).json()["personen"][0]["naam"] == ""
    assert client.put("/api/video/project", content=b"geen project").status_code == 400


def test_systeem_en_apparaten(client: TestClient) -> None:
    systeem = client.get("/api/systeem").json()
    assert systeem["versie"] and any(a.startswith("CPU") for a in systeem["apparaten"])
    apparaten = client.get("/api/apparaten").json()
    assert "CPU" in apparaten["apparaten"] and apparaten["gekozen"] is None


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
    assert client.get("/api/video/controle").json() == [
        {
            "camera": 0,
            "id": 1,
            "soort": "PERSOON",
            "nr": 1,
            "naam": "",
            "frame": 5,
            "reden": "ongeblurd",
        }
    ]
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


def _upload_map(client: TestClient, map_: Path, naam: str) -> None:
    """Zoals de pagina: begin, elk bestand met zijn relatieve pad, en klaar."""
    assert client.post(f"/api/invoer-map/{naam}").status_code == 201
    for pad in sorted(p for p in map_.rglob("*") if p.is_file()):
        relatief = pad.relative_to(map_).as_posix()
        antwoord = client.put(f"/api/invoer-map/{naam}/{relatief}", content=pad.read_bytes())
        assert antwoord.status_code == 201
    assert client.post(f"/api/invoer-map/{naam}/klaar").status_code == 201


def test_sense_export_uploaden_analyseren_en_downloaden(client: TestClient, export: Path) -> None:
    tweede = export / "Data" / "Export_test" / "Store" / "DivaStore_002"
    shutil.copytree(tweede.with_name("DivaStore_001"), tweede)
    _upload_map(client, export, "Export")
    (item,) = client.get("/api/invoer").json()
    assert (item["naam"], item["map"]) == ("Export", True)
    info = client.post("/api/video", json={"naam": "Export"}).json()
    assert [c["naam"] for c in info["cameras"]] == ["Camera 1", "Camera 2"] and info["camera"] == 0
    # Camera 2 analyseren; camera 1 blijft zonder werk
    info = client.put("/api/video/camera", json={"camera": 1}).json()
    assert info["camera"] == 1 and info["aantal"] == 40
    _start_analyse(client)
    assert [c["geanalyseerd"] for c in client.get("/api/video").json()["cameras"]] == [False, True]
    assert {t["camera"] for t in client.get("/api/video/controle").json()} == {1}
    assert client.post("/api/taak/export", json={}).status_code == 202
    assert _wacht(client)["uitkomst"] == "Export_geblurd"
    namen = {b["naam"]: b["map"] for b in client.get("/api/uitvoer").json()}
    assert namen == {"Export_geblurd": True, "Export_geblurd_rapport.txt": False}
    gezipt = zipfile.ZipFile(io.BytesIO(client.get("/api/uitvoer/Export_geblurd").content))
    assert "Export_geblurd/Program/SensePlayer.exe" in gezipt.namelist()
    assert client.delete("/api/uitvoer/Export_geblurd").status_code == 204


def test_sense_upload_weigert_pad_buiten_de_map(client: TestClient) -> None:
    for relatief in ("%2e%2e/boven.txt", "a/%2e%2e/%2e%2e/b.txt", "a//b.txt"):
        assert client.post("/api/invoer-map/Export").status_code == 201
        assert client.put(f"/api/invoer-map/Export/{relatief}", content=b"x").status_code == 400
        # Na een fout is de hele upload weg: er kan opnieuw begonnen worden
    assert client.post("/api/invoer-map/Export").status_code == 201
    assert client.get("/api/invoer").json() == []


def test_map_zonder_cameras_is_geen_sense(client: TestClient, tmp_path: Path) -> None:
    (tmp_path / "leeg").mkdir()
    (tmp_path / "leeg" / "x.txt").write_text("x")
    _upload_map(client, tmp_path / "leeg", "Leeg")
    assert client.post("/api/video", json={"naam": "Leeg"}).json()["fout"] == "fout_geen_sense"


def test_masker_automatisch_volgen(client: TestClient, open_video: dict[str, Any]) -> None:
    # Het witte blok in de testvideo beweegt (10 px per frame): het masker gaat mee
    _masker(client, "nieuw", vorm="rechthoek", frame=0, punten=[[20, 100], [70, 150]])
    assert client.post("/api/taak/volg", json={"index": 5, "frame": 0}).status_code == 400
    assert client.post("/api/taak/volg", json={"index": 0, "frame": 0}).status_code == 202
    assert _wacht(client)["status"] == "klaar"
    assert len(client.get("/api/video").json()["maskers"][0]["sleutels"]) > 1


def test_batch_zet_resultaten_in_de_uitvoer(
    client: TestClient, open_video: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    gedaan: list[Any] = []

    def nep(paden: list[Path], *args: Any) -> list[Path]:
        gedaan.append((paden, args[3]))
        uit = [p.with_name(p.stem + "_geblurd.mp4") for p in paden]
        for pad in uit:
            pad.write_bytes(b"video")
            pad.with_suffix(".txt").write_text("rapport")
        return uit

    monkeypatch.setattr(werkruimte, "verwerk", nep)
    client.put("/api/invoer/tweede_geblurd.mp4", content=b"eerdere uitvoer")
    assert client.post("/api/taak/batch", json={"kwaliteit": "snel"}).status_code == 202
    assert _wacht(client)["uitkomst"] == "test_geblurd.mp4"
    # Eerdere uitvoer wordt niet nog eens geblurd; de resultaten staan in de uitvoer
    assert [p.name for p in gedaan[0][0]] == ["test.mp4"]
    assert {b["naam"] for b in client.get("/api/uitvoer").json()} == {
        "test_geblurd.mp4",
        "test_geblurd.txt",
    }


def test_afspelen_op_snelheid_en_achteruit(client: TestClient, open_video: dict[str, Any]) -> None:
    def wit_op(nummer: int) -> bool:
        beeld = _jpeg(client.get(f"/api/video/frame/{nummer}.jpg"))
        return bool(beeld[120, 30 + nummer * 10].mean() > 200)

    # Vooruit met stap 2, dan achteruit met stap 3 en met stap 1, dan een sprong
    reeks = [0, 2, 4, 6, 8, 7, 4, 1, 2, 1, 0, 12, 19]
    assert all(wit_op(n) for n in reeks)
    assert client.get("/api/video/frame/20.jpg").status_code == 404
