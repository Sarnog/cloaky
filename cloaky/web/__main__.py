"""Startpunt van de webversie: `python -m cloaky.web` of het commando `cloaky-web`."""

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

from cloaky.kern.logboek import datamap, start_logboek
from cloaky.web import vertaling

LOCALHOST = "127.0.0.1"
STANDAARD_POORT = 8080


def lees_argumenten(argumenten: list[str] | None = None) -> argparse.Namespace:
    ouder = argparse.ArgumentParser(prog="cloaky-web", description=vertaling.tekst("ondertitel"))
    ouder.add_argument(
        "--host", default=LOCALHOST, help="adres om op te luisteren (standaard: alleen deze pc)"
    )
    ouder.add_argument("--poort", type=int, default=STANDAARD_POORT)
    ouder.add_argument(
        "--data", type=Path, default=datamap() / "web", help="map voor invoer en uitvoer"
    )
    ouder.add_argument("--tls-cert", type=Path, help="certificaat voor https")
    ouder.add_argument("--tls-sleutel", type=Path, help="privésleutel bij het certificaat")
    ouder.add_argument("--zelftest", action="store_true", help="laad alle onderdelen en stop")
    ouder.add_argument("--geen-browser", action="store_true", help="open de pagina niet zelf")
    return ouder.parse_args(argumenten)


def main(argumenten: list[str] | None = None) -> int:
    opties = lees_argumenten(argumenten)
    start_logboek()
    # Pas hier laden: zware imports (OpenVINO, OpenCV) komen na het logboek, zoals bij de app
    import uvicorn

    from cloaky.kern.detector import voorlaad
    from cloaky.web.api import maak_app
    from cloaky.web.beveiliging import nieuw_token
    from cloaky.web.werkruimte import Werkruimte

    if opties.zelftest:
        # Voor de bouw van de zip: laadt Cloaky's onderdelen en modellen zonder server te starten
        from cloaky.kern.systeem import draai_zelftest

        return draai_zelftest()
    token = nieuw_token()
    versleuteld = bool(opties.tls_cert and opties.tls_sleutel)
    adres = f"{'https' if versleuteld else 'http'}://{opties.host}:{opties.poort}/?token={token}"
    print(vertaling.tekst("start").format(adres=adres), flush=True)
    if opties.host != LOCALHOST and not versleuteld:
        print(vertaling.tekst("waarschuwing_onversleuteld"), file=sys.stderr, flush=True)
    if opties.host == LOCALHOST and not opties.geen_browser:
        threading.Timer(1.0, webbrowser.open, args=(adres,)).start()
    voorlaad()
    uvicorn.run(
        maak_app(Werkruimte(opties.data), token),
        host=opties.host,
        port=opties.poort,
        ssl_certfile=opties.tls_cert,
        ssl_keyfile=opties.tls_sleutel,
        log_level="warning",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
