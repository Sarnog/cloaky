"""De webinterface: JSON-routes rond de werkruimte, plus de pagina zelf."""

from collections.abc import Awaitable, Callable
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path
from typing import Any

from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response, StreamingResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from cloaky import BRONCODE_URL, __version__, taal
from cloaky.kern.controle import controleer
from cloaky.kern.detector import Kwaliteit, apparaat_keuze, kies_apparaat, rekenapparaten, voorlaad
from cloaky.kern.systeem import systeeminfo
from cloaky.kern.typen import soort_van, volgnummer
from cloaky.web import vertaling
from cloaky.web.bestanden import BestandsFout
from cloaky.web.beveiliging import Toegangscontrole
from cloaky.web.taken import Bezig
from cloaky.web.video import bewerkt
from cloaky.web.werkruimte import Werkruimte
from cloaky.web.zipstroom import zip_van_map

# Een kader of vorm verandert bij elke wijziging; de browser mag een beeld dus nooit onthouden
GEEN_CACHE = {"Cache-Control": "no-store"}
# Grootste breedte die de voorvertoning mag aanvragen (een 8K-frame als JPEG is onnodig groot)
MAX_BREEDTE = 1920


def _ruimte(verzoek: Request) -> Werkruimte:
    ruimte: Werkruimte = verzoek.app.state.werkruimte
    return ruimte


async def _json(verzoek: Request) -> Any:
    try:
        return await verzoek.json()
    except ValueError as fout:
        raise ValueError(vertaling.FOUT_INVOER) from fout


# --- bestanden ---------------------------------------------------------------------------------


def _lijst(naam: str) -> Callable[[Request], Response]:
    def lijst(verzoek: Request) -> Response:
        map_ = getattr(_ruimte(verzoek), naam)
        return JSONResponse([asdict(b) for b in map_.lijst()])

    return lijst


async def upload(verzoek: Request) -> Response:
    verwacht = int(verzoek.headers.get("content-length") or 0)
    await _ruimte(verzoek).invoer.ontvang(verzoek.path_params["naam"], verzoek.stream(), verwacht)
    return Response(status_code=201)


def verwijder_invoer(verzoek: Request) -> Response:
    _ruimte(verzoek).verwijder_invoer(verzoek.path_params["naam"])
    return Response(status_code=204)


async def begin_map(verzoek: Request) -> Response:
    _ruimte(verzoek).invoer.begin_map(verzoek.path_params["naam"])
    return Response(status_code=201)


async def upload_in_map(verzoek: Request) -> Response:
    """Eén bestand van een Sense-export die per bestand binnenkomt; bij een fout is alles weg."""
    invoer, naam = _ruimte(verzoek).invoer, verzoek.path_params["naam"]
    verwacht = int(verzoek.headers.get("content-length") or 0)
    try:
        await invoer.ontvang_in(naam, verzoek.path_params["relatief"], verzoek.stream(), verwacht)
    except BaseException:
        invoer.breek_map_af(naam)
        raise
    return Response(status_code=201)


def rond_map_af(verzoek: Request) -> Response:
    _ruimte(verzoek).invoer.rond_map_af(verzoek.path_params["naam"])
    return Response(status_code=201)


def download(verzoek: Request) -> Response:
    """Een bestand; een map (Sense-export) komt als zip, terwijl hij verstuurd wordt."""
    pad = _ruimte(verzoek).uitvoer.bestand(verzoek.path_params["naam"])
    if pad.is_dir():
        return StreamingResponse(
            zip_van_map(pad),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{pad.name}.zip"'},
        )
    return FileResponse(pad, filename=pad.name)


def verwijder_uitvoer(verzoek: Request) -> Response:
    _ruimte(verzoek).uitvoer.verwijder(verzoek.path_params["naam"])
    return Response(status_code=204)


# --- de geopende video -------------------------------------------------------------------------


async def open_video(verzoek: Request) -> Response:
    naam = (await _json(verzoek))["naam"]
    video = await run_in_threadpool(_ruimte(verzoek).open, naam)
    return JSONResponse(video.info())


def video_info(verzoek: Request) -> Response:
    """De geopende video, of null als er geen is (de pagina vraagt dit bij elk bezoek)."""
    video = _ruimte(verzoek).huidige
    return JSONResponse(video.info() if video else None)


async def kies_camera(verzoek: Request) -> Response:
    video = _ruimte(verzoek).geopend
    await run_in_threadpool(video.kies_camera, (await _json(verzoek))["camera"])
    return JSONResponse(video.info())


async def zet_keuze(verzoek: Request) -> Response:
    video = _ruimte(verzoek).geopend
    await run_in_threadpool(video.zet_keuze, await _json(verzoek))
    return JSONResponse(video.info())


async def masker_actie(verzoek: Request) -> Response:
    """Nieuw masker, sleutelframe, bereik, naam of verwijderen (zie maskers.ACTIES)."""
    video = _ruimte(verzoek).geopend
    await run_in_threadpool(video.masker_actie, verzoek.path_params["actie"], await _json(verzoek))
    return JSONResponse(video.info())


async def wissel(verzoek: Request) -> Response:
    data = await _json(verzoek)
    video = _ruimte(verzoek).geopend
    await run_in_threadpool(video.wissel, int(data["id"]), int(data["frame"]))
    return JSONResponse(video.info())


async def ongedaan(verzoek: Request) -> Response:
    """Ongedaan maken (stap -1) of opnieuw (stap 1)."""
    video = _ruimte(verzoek).geopend
    stap = (await _json(verzoek))["stap"]
    await run_in_threadpool(video.ongedaan, -1 if stap < 0 else 1)
    return JSONResponse(video.info())


def project_downloaden(verzoek: Request) -> Response:
    video = _ruimte(verzoek).geopend
    naam = f"{Path(video.werk.titel.split(' · ')[0]).stem}.cloaky"
    return Response(
        video.project_bytes(),
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{naam}"'},
    )


async def project_openen(verzoek: Request) -> Response:
    video = _ruimte(verzoek).geopend
    await run_in_threadpool(video.open_project, await verzoek.body())
    return JSONResponse(video.info())


def frame(verzoek: Request) -> Response:
    """Het frame als JPEG: `breedte` bepaalt de grootte, `blur=1` toont het resultaat."""
    breedte = min(int(verzoek.query_params.get("breedte", MAX_BREEDTE)), MAX_BREEDTE)
    geblurd = verzoek.query_params.get("blur") == "1"
    jpeg = _ruimte(verzoek).geopend.voorbeeld(
        verzoek.path_params["nummer"], breedte, geblurd=geblurd
    )
    if jpeg is None:
        raise BestandsFout(vertaling.FOUT_NIET_GEVONDEN, 404)
    return Response(jpeg, media_type="image/jpeg", headers=GEEN_CACHE)


def kaders(verzoek: Request) -> Response:
    return JSONResponse(
        _ruimte(verzoek).geopend.kaders(verzoek.path_params["nummer"]), headers=GEEN_CACHE
    )


def controle(verzoek: Request) -> Response:
    """Sporen die kort, onzeker of ongeblurd zijn, om vóór het exporteren na te kijken."""
    video = _ruimte(verzoek).geopend
    return JSONResponse(
        [
            {
                "camera": nummer,
                "id": t.persoon_id,
                "soort": soort_van(t.persoon_id).name,
                "nr": volgnummer(t.persoon_id),
                "naam": werk.namen.get(t.persoon_id, ""),
                "frame": t.frame,
                "reden": t.reden.value,
            }
            for nummer, werk in enumerate(video.project.werken)
            if bewerkt(werk)
            for t in controleer(video.analyse(werk), video.fps(werk), video.keuze(werk))
        ]
    )


# --- taken ---------------------------------------------------------------------------------------


def taak(verzoek: Request) -> Response:
    huidig = _ruimte(verzoek).taken.huidig
    return JSONResponse(huidig.als_dict() if huidig else None, headers=GEEN_CACHE)


async def start_analyse(verzoek: Request) -> Response:
    """Analyseert de hele video of een `stuk` (eerste en laatste frame); `interval` mag leeg."""
    data = await _json(verzoek)
    stuk = tuple(data["stuk"]) if data.get("stuk") else None
    taak = _ruimte(verzoek).analyseer(Kwaliteit(data["kwaliteit"]), data.get("interval"), stuk)
    return JSONResponse(taak.als_dict(), status_code=202)


async def start_volgen(verzoek: Request) -> Response:
    data = await _json(verzoek)
    taak = _ruimte(verzoek).volg(int(data["index"]), int(data["frame"]))
    return JSONResponse(taak.als_dict(), status_code=202)


async def start_batch(verzoek: Request) -> Response:
    taak = _ruimte(verzoek).batch(Kwaliteit((await _json(verzoek))["kwaliteit"]))
    return JSONResponse(taak.als_dict(), status_code=202)


def start_export(verzoek: Request) -> Response:
    return JSONResponse(_ruimte(verzoek).exporteer().als_dict(), status_code=202)


def annuleer(verzoek: Request) -> Response:
    _ruimte(verzoek).taken.annuleer()
    return Response(status_code=202)


# --- het systeem ---------------------------------------------------------------------------------


def systeem(_: Request) -> Response:
    """Versies en rekenapparaten, voor het Over-venster."""
    info = systeeminfo()
    return JSONResponse(
        {
            "versie": __version__,
            "openvino": info.openvino,
            "ffmpeg": info.ffmpeg,
            "apparaten": info.apparaten,
            "broncode": BRONCODE_URL,
        }
    )


async def apparaten(verzoek: Request) -> Response:
    """De rekenapparaten en welk er vastgezet is (null: automatisch)."""
    if verzoek.method == "PUT":
        kies_apparaat((await _json(verzoek))["keuze"] or None)
        voorlaad()
    return JSONResponse(
        {"apparaten": await run_in_threadpool(rekenapparaten), "gekozen": apparaat_keuze()}
    )


# --- talen -------------------------------------------------------------------------------------


def talen(_: Request) -> Response:
    """De beschikbare talen (code en eigen naam) en de taal die de server zelf kiest."""
    return JSONResponse({"talen": taal.beschikbaar(), "standaard": taal.gekozen_taal()})


def teksten(verzoek: Request) -> Response:
    """Alle teksten van de pagina in de gevraagde taal (onbekend: die van de server)."""
    code = verzoek.query_params.get("taal", "")
    return JSONResponse(
        vertaling.voor_browser(code if code in taal.beschikbaar() else taal.gekozen_taal())
    )


# --- de app --------------------------------------------------------------------------------------


def _fout(status: int, sleutel: str, reden: str = "") -> JSONResponse:
    """Een fout voor de pagina: de sleutel van de tekst (die vertaalt hem) en wat erin past."""
    return JSONResponse({"fout": sleutel, "reden": reden}, status_code=status)


def _foutafhandeling() -> dict[type[Exception], Callable[[Request, Any], Awaitable[Response]]]:
    async def bestandsfout(_: Request, fout: BestandsFout) -> Response:
        return _fout(fout.status, str(fout), fout.reden)

    async def bezig(_: Request, __: Bezig) -> Response:
        return _fout(409, vertaling.FOUT_BEZIG)

    async def onbruikbaar(_: Request, fout: ValueError | KeyError | TypeError) -> Response:
        return _fout(400, vertaling.FOUT_INVOER)

    return {
        BestandsFout: bestandsfout,
        Bezig: bezig,
        ValueError: onbruikbaar,
        KeyError: onbruikbaar,
    }


def maak_app(werkruimte: Werkruimte, token: str) -> Starlette:
    routes = [
        Route("/api/talen", talen),
        Route("/api/teksten", teksten),
        Route("/api/invoer", _lijst("invoer")),
        Route("/api/invoer/{naam}", upload, methods=["PUT"]),
        Route("/api/invoer/{naam}", verwijder_invoer, methods=["DELETE"]),
        Route("/api/invoer-map/{naam}", begin_map, methods=["POST"]),
        Route("/api/invoer-map/{naam}/klaar", rond_map_af, methods=["POST"]),
        Route("/api/invoer-map/{naam}/{relatief:path}", upload_in_map, methods=["PUT"]),
        Route("/api/uitvoer", _lijst("uitvoer")),
        Route("/api/uitvoer/{naam}", download),
        Route("/api/uitvoer/{naam}", verwijder_uitvoer, methods=["DELETE"]),
        Route("/api/video", open_video, methods=["POST"]),
        Route("/api/video", video_info),
        Route("/api/video/camera", kies_camera, methods=["PUT"]),
        Route("/api/video/keuze", zet_keuze, methods=["PATCH"]),
        Route("/api/video/masker/{actie}", masker_actie, methods=["POST"]),
        Route("/api/video/wissel", wissel, methods=["POST"]),
        Route("/api/video/ongedaan", ongedaan, methods=["POST"]),
        Route("/api/video/project", project_downloaden),
        Route("/api/video/project", project_openen, methods=["PUT"]),
        Route("/api/video/frame/{nummer:int}.jpg", frame),
        Route("/api/video/frame/{nummer:int}/kaders", kaders),
        Route("/api/video/controle", controle),
        Route("/api/taak", taak),
        Route("/api/taak", annuleer, methods=["DELETE"]),
        Route("/api/taak/analyse", start_analyse, methods=["POST"]),
        Route("/api/taak/export", start_export, methods=["POST"]),
        Route("/api/taak/volg", start_volgen, methods=["POST"]),
        Route("/api/taak/batch", start_batch, methods=["POST"]),
        Route("/api/systeem", systeem),
        Route("/api/apparaten", apparaten, methods=["GET", "PUT"]),
        Mount("/", StaticFiles(directory=str(files("cloaky.web").joinpath("static")), html=True)),
    ]
    app = Starlette(
        routes=routes,
        middleware=[Middleware(Toegangscontrole, token=token)],
        exception_handlers=_foutafhandeling(),
    )
    app.state.werkruimte = werkruimte
    return app
