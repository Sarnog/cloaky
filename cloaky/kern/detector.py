"""YOLO26n-pose via OpenVINO: per frame alle personen met lichaamspunten."""

import threading
from collections.abc import Callable, Iterator
from concurrent.futures import Future
from importlib.resources import files
from math import ceil
from time import perf_counter

import cv2
import numpy as np
import openvino as ov

from cloaky import teksten
from cloaky.kern.bron import Beeld
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon

MODEL = "yolo26n-pose.xml"
# Het model is op 640x640 geëxporteerd; andere formaten krijgen grijze randen (letterbox)
INVOER = 640
GRIJS = 114
# Een persoon telt pas mee met voldoende zekerheid én voldoende goed zichtbare lichaamspunten:
# dat weert lampen, bomen en andere dingen die even op een persoon lijken
MIN_ZEKERHEID = 0.35
MIN_PUNT = 0.5
MIN_ZICHTBAAR = 7
# Grote beelden gaan in tegels van ongeveer deze breedte door het model: in één keer op 640 pixels
# verkleind zou een persoon op afstand te klein worden om te herkennen
TEGEL = 2 * INVOER
OVERLAP = 0.2
# Een box die zo dicht (pixels) langs een tegelrand ligt is afgesneden; de buurtegel ziet hem heel
RAND = 10
# Twee boxen met meer overlap dan dit zijn dezelfde persoon, in twee tegels gevonden
DUBBEL = 0.5
# Rekenapparaten in volgorde van voorkeur: eerst de iGPU, dan de CPU
APPARATEN = ("GPU", "CPU")
# Een opstelling wordt gemeten met zoveel tegels per gelijktijdig verzoek (na een opwarmronde)
TEGELS_METING = 6


class Detector:
    def __init__(self) -> None:
        core = ov.Core()
        model = core.read_model(str(files("cloaky.modellen").joinpath(MODEL)))
        # Elke opstelling (iGPU, CPU, en beide tegelijk) meten met meerdere tegels tegelijk; de
        # snelste wint. Zo werkt dit op elke pc zonder aannames en valt het terug op de CPU.
        kandidaten = []
        for apparaten, naam, opties in _opstellingen(core):
            try:
                wachtrij = ov.AsyncInferQueue(core.compile_model(model, naam, opties))
                kandidaten.append((_meet(wachtrij), apparaten, wachtrij))
            except RuntimeError:
                # Defecte of ontbrekende driver: deze opstelling valt af
                continue
        if not kandidaten:
            raise RuntimeError(teksten.FOUT_GEEN_CPU)
        duur, apparaten, self._wachtrij = min(kandidaten, key=lambda k: k[0])
        self._wachtrij.set_callback(_klaar)
        self._tegelduur = duur
        # Zoveel tegels worden tegelijk verwerkt; de aanroeper houdt daar rekening mee
        self.parallel = len(self._wachtrij)
        namen = " + ".join(core.get_property(a, "FULL_DEVICE_NAME") for a in apparaten)
        self.apparaat = f"{' + '.join(apparaten)}: {namen}, {duur * 1000:.0f} ms per tegel"

    def beeldduur(self, breedte: int, hoogte: int) -> float:
        """Rekentijd (seconden) per beeld van dit formaat, bij volle benutting van de opstelling."""
        return self._tegelduur * ceil(breedte / TEGEL) * ceil(hoogte / TEGEL)

    def detecteer(self, beeld: Beeld) -> list[Persoon]:
        """Alle personen in het beeld, in pixels van het originele frame."""
        return self.indienen(beeld).result()

    def indienen(self, beeld: Beeld) -> Future[list[Persoon]]:
        """Zet de tegels van een beeld klaar voor het model en geeft direct een toezegging terug.

        Meerdere beelden kunnen zo tegelijk lopen; wacht het model op dat moment op een vrij
        verzoek, dan wacht deze aanroep mee (vanzelf een begrenzing van het werk in uitvoering).
        """
        hoogte, breedte = beeld.shape[:2]
        tegels = list(_tegels(beeld))
        canvassen = [_canvas(tegel) for _, _, tegel in tegels]
        invoeren = [_invoer(canvas) for canvas, *_ in canvassen]
        toezegging: Future[list[Persoon]] = Future()
        uitvoer: dict[int, np.ndarray] = {}
        slot = threading.Lock()

        def ontvang(index: int, uit: np.ndarray) -> None:
            """Wordt per klare tegel aangeroepen, vanuit een thread van OpenVINO."""
            with slot:
                uitvoer[index] = uit
                if len(uitvoer) < len(tegels):
                    return
            try:
                personen = []
                for index, (x, y, tegel) in enumerate(tegels):
                    _, schaal, dx, dy = canvassen[index]
                    tb, th = tegel.shape[1], tegel.shape[0]
                    for persoon in _personen(uitvoer[index], schaal, dx, dy, tb, th):
                        persoon = persoon.verschuif(x, y)
                        if not _afgesneden(persoon.box, x, y, tb, th, breedte, hoogte):
                            personen.append(persoon)
                toezegging.set_result(_ontdubbel(personen))
            except Exception as fout:
                toezegging.set_exception(fout)

        for index, invoer in enumerate(invoeren):
            self._wachtrij.start_async({0: invoer}, userdata=(index, ontvang))
        return toezegging


def _klaar(
    verzoek: ov.InferRequest, userdata: tuple[int, Callable[[int, np.ndarray], None]]
) -> None:
    """Callback van de wachtrij: geeft de uitvoer van één tegel door aan zijn beeld."""
    index, ontvang = userdata
    ontvang(index, np.asarray(verzoek.get_output_tensor(0).data[0]).copy())


Opstelling = tuple[tuple[str, ...], str, dict[str, str]]


def _opstellingen(core: ov.Core) -> list[Opstelling]:
    """Te meten opstellingen: elk beschikbaar apparaat alleen, en iGPU + CPU samen."""
    beschikbaar = tuple(a for a in APPARATEN if a in core.available_devices)
    opstellingen: list[Opstelling] = [
        ((a,), a, {"PERFORMANCE_HINT": "THROUGHPUT"}) for a in beschikbaar
    ]
    if len(beschikbaar) == len(APPARATEN):
        # AUTO met deze hint verdeelt het werk over beide apparaten
        opstellingen.append(
            (beschikbaar, "AUTO:GPU,CPU", {"PERFORMANCE_HINT": "CUMULATIVE_THROUGHPUT"})
        )
    return opstellingen


def _canvas(beeld: Beeld) -> tuple[Beeld, float, int, int]:
    """Beeld op het vaste modelformaat: gecentreerd met grijze randen (letterbox).

    Geeft (canvas, schaal, dx, dy); (dx, dy) is de grijze rand links en boven.
    """
    hoogte, breedte = beeld.shape[:2]
    schaal = INVOER / max(hoogte, breedte)
    b, h = round(breedte * schaal), round(hoogte * schaal)
    canvas = np.full((INVOER, INVOER, 3), GRIJS, np.uint8)
    dx, dy = (INVOER - b) // 2, (INVOER - h) // 2
    canvas[dy : dy + h, dx : dx + b] = cv2.resize(beeld, (b, h), interpolation=cv2.INTER_AREA)
    return canvas, schaal, dx, dy


def _personen(uit: np.ndarray, schaal: float, dx: int, dy: int, b: int, h: int) -> list[Persoon]:
    """Zet de modeluitvoer (1000, 57) om naar personen in pixels van de tegel.

    Per rij: x1 y1 x2 y2 zekerheid klasse + 17 punten van (x, y, zekerheid).
    """
    personen = []
    for rij in uit[uit[:, 4] >= MIN_ZEKERHEID]:
        punten = rij[6:].reshape(AANTAL_PUNTEN, 3).copy()
        if (punten[:, 2] >= MIN_PUNT).sum() < MIN_ZICHTBAAR:
            continue
        punten[:, :2] = (punten[:, :2] - (dx, dy)) / schaal
        x1, y1, x2, y2 = (rij[:4] - (dx, dy, dx, dy)) / schaal
        personen.append(Persoon(Box(x1, y1, x2, y2).begrens(b, h), punten, float(rij[4])))
    return personen


def _invoer(canvas: Beeld) -> np.ndarray:
    """BGR naar RGB, HWC naar NCHW, 0-255 naar 0-1."""
    return canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255


def _meet(wachtrij: ov.AsyncInferQueue) -> float:
    """Gemiddelde seconden per tegel bij zoveel tegels tegelijk als de opstelling aankan."""
    invoer = _invoer(np.full((INVOER, INVOER, 3), GRIJS, np.uint8))
    aantal = len(wachtrij) * TEGELS_METING

    def ronde() -> float:
        start = perf_counter()
        for _ in range(aantal):
            wachtrij.start_async({0: invoer})
        wachtrij.wait_all()
        return perf_counter() - start

    # De eerste ronde is opwarmen; alleen de tweede telt
    ronde()
    return ronde() / aantal


def _tegels(beeld: Beeld) -> Iterator[tuple[int, int, Beeld]]:
    """Verdeelt het beeld in overlappende tegels; een klein beeld blijft één tegel."""
    hoogte, breedte = beeld.shape[:2]
    kolommen, rijen = ceil(breedte / TEGEL), ceil(hoogte / TEGEL)
    # Tegelafmeting zo dat `kolommen` tegels met OVERLAP precies de hele breedte beslaan
    tb = ceil(breedte / (kolommen - (kolommen - 1) * OVERLAP))
    th = ceil(hoogte / (rijen - (rijen - 1) * OVERLAP))
    for rij in range(rijen):
        for kolom in range(kolommen):
            x = round(kolom * (breedte - tb) / max(kolommen - 1, 1))
            y = round(rij * (hoogte - th) / max(rijen - 1, 1))
            yield x, y, beeld[y : y + th, x : x + tb]


def _afgesneden(box: Box, x: int, y: int, tb: int, th: int, breedte: int, hoogte: int) -> bool:
    """Raakt de box een tegelrand die binnen het beeld ligt? Dan ziet de buurtegel hem heel."""
    return (
        (x > 0 and box.x1 <= x + RAND)
        or (y > 0 and box.y1 <= y + RAND)
        or (x + tb < breedte and box.x2 >= x + tb - RAND)
        or (y + th < hoogte and box.y2 >= y + th - RAND)
    )


def _ontdubbel(personen: list[Persoon]) -> list[Persoon]:
    """Houdt van twee overlappende boxen (zelfde persoon in twee tegels) de zekerste."""
    behouden: list[Persoon] = []
    for persoon in sorted(personen, key=lambda p: -p.zekerheid):
        if all(persoon.box.iou(p.box) < DUBBEL for p in behouden):
            behouden.append(persoon)
    return behouden
