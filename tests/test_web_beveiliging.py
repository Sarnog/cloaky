"""Toegangscontrole van de webversie: zonder token komt niemand binnen."""

import pytest
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response
from starlette.routing import Route
from starlette.testclient import TestClient

from cloaky.web import beveiliging
from cloaky.web.beveiliging import COOKIE, Toegangscontrole

TOKEN = "geheim-token"


def _geheim(_: Request) -> Response:
    return PlainTextResponse("binnen")


@pytest.fixture
def client() -> TestClient:
    app = Starlette(
        routes=[Route("/geheim", _geheim)], middleware=[Middleware(Toegangscontrole, token=TOKEN)]
    )
    return TestClient(app, follow_redirects=False)


def test_zonder_token_geen_toegang(client: TestClient) -> None:
    assert client.get("/geheim").status_code == 401
    assert client.get("/geheim", headers={"Authorization": "Bearer fout"}).status_code == 401
    assert client.get("/geheim?token=fout").status_code == 401


def test_bearer_token_geeft_toegang(client: TestClient) -> None:
    antwoord = client.get("/geheim", headers={"Authorization": f"Bearer {TOKEN}"})
    assert (antwoord.status_code, antwoord.text) == (200, "binnen")


def test_token_in_link_wordt_een_cookie_en_verdwijnt_uit_de_url(client: TestClient) -> None:
    antwoord = client.get(f"/geheim?token={TOKEN}")
    assert (antwoord.status_code, antwoord.headers["location"]) == (303, "/geheim")
    cookie = antwoord.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.get("/geheim", cookies={COOKIE: TOKEN}).text == "binnen"


def test_token_in_link_telt_alleen_bij_ophalen(client: TestClient) -> None:
    assert client.post(f"/geheim?token={TOKEN}").status_code == 401


def test_eigen_token_uit_de_omgeving(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(beveiliging.OMGEVING_TOKEN, "mijn-token")
    assert beveiliging.nieuw_token() == "mijn-token"
    monkeypatch.delenv(beveiliging.OMGEVING_TOKEN)
    assert len(beveiliging.nieuw_token()) >= 24
