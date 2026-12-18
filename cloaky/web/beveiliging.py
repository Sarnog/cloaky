"""Toegangscontrole van de webversie: één geheim token, standaard alleen op de eigen pc bereikbaar.

Het token staat in de link die bij het starten getoond wordt. Het eerste bezoek met `?token=...`
zet het in een cookie (alleen voor dezelfde site, niet leesbaar voor scripts) en stuurt door naar
een schone URL; scripts en curl kunnen ook `Authorization: Bearer <token>` meesturen.
"""

import os
import secrets

from starlette.requests import Request
from starlette.responses import PlainTextResponse, RedirectResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from cloaky.web import vertaling

COOKIE = "cloaky_token"
# Wie een eigen token wil (bv. in een container) zet dit; anders wordt er bij elke start een nieuw
# gemaakt
OMGEVING_TOKEN = "CLOAKY_TOKEN"


def nieuw_token() -> str:
    return os.environ.get(OMGEVING_TOKEN) or secrets.token_urlsafe(24)


class Toegangscontrole:
    """ASGI-laag die elk verzoek zonder geldig token weigert (ook de pagina zelf)."""

    def __init__(self, app: ASGIApp, token: str) -> None:
        self._app = app
        self._token = token

    def _klopt(self, waarde: str | None) -> bool:
        # Constante tijd: een aanvaller kan het token niet letter voor letter raden
        return bool(waarde) and secrets.compare_digest(waarde.encode(), self._token.encode())  # type: ignore[union-attr]

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        verzoek = Request(scope)
        bearer = verzoek.headers.get("authorization", "").removeprefix("Bearer ")
        if self._klopt(verzoek.cookies.get(COOKIE)) or self._klopt(bearer):
            await self._app(scope, receive, send)
            return
        await self._inloggen(verzoek)(scope, receive, send)

    def _inloggen(self, verzoek: Request) -> Response:
        """Een geldig token in de link wordt een cookie; anders volgt een uitleg (401)."""
        url = verzoek.url
        if verzoek.method == "GET" and self._klopt(verzoek.query_params.get("token")):
            antwoord = RedirectResponse(url.path, status_code=303)
            antwoord.set_cookie(
                COOKIE, self._token, httponly=True, samesite="strict", secure=url.scheme == "https"
            )
            return antwoord
        return PlainTextResponse(vertaling.tekst("geen_toegang"), status_code=401)
