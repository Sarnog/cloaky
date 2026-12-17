"""Eén object volgen met VitTrack (een klein ViT-model) via OpenVINO op het snelste rekenapparaat.

Per frame kijkt het model alleen naar een uitsnede rond het object, dus de duur hangt niet af van
de resolutie van de video (de OpenCV-tracker MIL rekende over het hele beeld, alleen op de CPU).
"""

from contextlib import suppress
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from math import ceil, sqrt
from operator import attrgetter
from time import perf_counter

import cv2
import numpy as np
import openvino as ov

from cloaky import teksten
from cloaky.kern.bron import Beeld
from cloaky.kern.detector import apparaat_keuze, nieuwe_core, rekenapparaten

MODEL = "vittrack.xml"
# Uitsnede rond het object, als veelvoud van de zijde van zijn (vierkante) omvang, en de
# bijbehorende modelinvoer in pixels: het sjabloon (object) en het zoekgebied (waar het heen kan)
SJABLOON = (2, 128)
ZOEKEN = (4, 256)
# Het model geeft het object terug op een raster van zoveel cellen
RASTER = 16
# Het zoekgebied weegt zwaarder naar het midden (Hann-venster, zoals bij OSTrack), zodat een
# gelijkend voorwerp aan de rand het object niet overneemt; zoveel is het aandeel van het venster
VENSTER = 0.49
# Onder deze zekerheid van het model is het object kwijt
MIN_SCORE = 0.2
# Invoer: RGB met de ImageNet-waarden
GEMIDDELD = np.array([0.485, 0.456, 0.406], np.float32)
SPREIDING = np.array([0.229, 0.224, 0.225], np.float32)
# Zo klein mag het object niet worden (pixels), anders valt er niets meer te volgen
MIN_ZIJDE = 4
# Een meting is opwarmen en daarna het gemiddelde van zoveel rondes
OPWARMEN = 2
METING = 5

HANN = np.outer(np.hanning(RASTER), np.hanning(RASTER)).astype(np.float32)

Vak = tuple[float, float, float, float]


@dataclass(frozen=True)
class Volgmodel:
    """Het gecompileerde model, het apparaat waarop het draait en de seconden per frame."""

    model: ov.CompiledModel
    apparaat: str
    duur: float

    @property
    def beschrijving(self) -> str:
        naam = ov.Core().get_property(self.apparaat, "FULL_DEVICE_NAME")
        return f"{self.apparaat}: {naam}, {self.duur * 1000:.0f} ms per frame"


@cache
def volgmodel(keuze: str | None) -> Volgmodel:
    """Compileert het model op elk rekenapparaat (CPU en iedere GPU) en houdt het snelste.

    Volgen gaat frame na frame, dus telt de wachttijd per frame en niet de doorvoer: apparaten
    combineren helpt hier niet, het snelste apparaat wel.
    """
    core = nieuwe_core()
    model = core.read_model(str(files("cloaky.modellen").joinpath(MODEL)))
    apparaten = list(rekenapparaten())
    # Een gekozen apparaat wordt niet vergeleken; werkt het niet (driver), dan alle apparaten
    for groep in ([keuze] if keuze in apparaten else [], apparaten):
        kandidaten = _compileer_en_meet(core, model, groep)
        if kandidaten:
            return min(kandidaten, key=attrgetter("duur"))
    raise RuntimeError(teksten.FOUT_GEEN_CPU)


def _compileer_en_meet(core: ov.Core, model: ov.Model, apparaten: list[str]) -> list[Volgmodel]:
    kandidaten = []
    for apparaat in apparaten:
        # Een defecte driver laat dit apparaat afvallen
        with suppress(RuntimeError):
            gecompileerd = core.compile_model(model, apparaat, {"PERFORMANCE_HINT": "LATENCY"})
            kandidaten.append(Volgmodel(gecompileerd, apparaat, _meet(gecompileerd)))
    return kandidaten


def volgapparaat() -> str:
    """Waarop het volgen draait en hoe snel, voor de statusbalk."""
    return volgmodel(apparaat_keuze()).beschrijving


def _meet(model: ov.CompiledModel) -> float:
    """Gemiddelde seconden per frame, na opwarmen (de eerste keer kost op de GPU het meeste)."""
    verzoek = model.create_infer_request()
    invoer = {
        "template": np.zeros((1, 3, SJABLOON[1], SJABLOON[1]), np.float32),
        "search": np.zeros((1, 3, ZOEKEN[1], ZOEKEN[1]), np.float32),
    }
    for _ in range(OPWARMEN):
        verzoek.infer(invoer)
    start = perf_counter()
    for _ in range(METING):
        verzoek.infer(invoer)
    return (perf_counter() - start) / METING


def _uitsnede(beeld: Beeld, vak: Vak, factor: int, zijde: int) -> tuple[np.ndarray, float]:
    """Vierkante uitsnede rond het vak (buiten het beeld zwart), als modelinvoer en met de schaal
    van beeldpixels naar invoerpixels."""
    x, y, b, h = vak
    maat = max(ceil(sqrt(b * h) * factor), 1)
    x1, y1 = round(x + b / 2 - maat / 2), round(y + h / 2 - maat / 2)
    hoogte, breedte = beeld.shape[:2]
    # Het deel van de uitsnede dat in het beeld ligt; de rest wordt opgevuld
    kijk = (max(x1, 0), max(y1, 0), min(x1 + maat, breedte), min(y1 + maat, hoogte))
    deel = cv2.copyMakeBorder(
        beeld[kijk[1] : kijk[3], kijk[0] : kijk[2]],
        kijk[1] - y1,
        y1 + maat - kijk[3],
        kijk[0] - x1,
        x1 + maat - kijk[2],
        cv2.BORDER_CONSTANT,
    )
    klein = cv2.resize(deel, (zijde, zijde), interpolation=cv2.INTER_LINEAR)
    # BGR naar RGB, normaliseren en HWC naar NCHW
    invoer = (klein[:, :, ::-1].astype(np.float32) / 255 - GEMIDDELD) / SPREIDING
    return invoer.transpose(2, 0, 1)[None].copy(), zijde / maat


class ObjectVolger:
    """Volgt één object: `start` met het beginvak, daarna `volg` per opvolgend frame."""

    def __init__(self) -> None:
        self.model = volgmodel(apparaat_keuze())
        self._verzoek = self.model.model.create_infer_request()
        self._sjabloon: np.ndarray
        self._vak: Vak

    def start(self, beeld: Beeld, vak: Vak) -> None:
        self._sjabloon, _ = _uitsnede(beeld, vak, *SJABLOON)
        self._vak = vak

    def volg(self, beeld: Beeld) -> Vak | None:
        """Het nieuwe vak (x, y, breedte, hoogte) in dit frame, of None als het object kwijt is."""
        zoek, schaal = _uitsnede(beeld, self._vak, *ZOEKEN)
        score, grootte, verschuiving = self._verzoek.infer(
            {"template": self._sjabloon, "search": zoek}
        ).values()
        gewogen = score[0, 0] * (1 - VENSTER) + HANN * VENSTER
        rij, kolom = np.unravel_index(np.argmax(gewogen), gewogen.shape)
        if score[0, 0, rij, kolom] < MIN_SCORE:
            return None
        # Midden (met verschuiving binnen de cel) en afmeting als aandeel van de uitsnede, terug
        # naar pixels van het beeld; de uitsnede liep om het midden van het vorige vak
        eenheid = ZOEKEN[1] / schaal
        x, y, b, h = self._vak
        cel = np.array([kolom, rij]) + verschuiving[0, :, rij, kolom]
        midden_x, midden_y = cel / RASTER * eenheid + (x + b / 2, y + h / 2) - eenheid / 2
        breedte, hoogte = np.maximum(grootte[0, :, rij, kolom] * eenheid, MIN_ZIJDE)
        self._vak = (
            float(midden_x - breedte / 2),
            float(midden_y - hoogte / 2),
            float(breedte),
            float(hoogte),
        )
        return self._vak
