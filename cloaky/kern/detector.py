"""YOLO26n-pose via OpenVINO: per frame alle personen met lichaamspunten."""

from collections.abc import Iterator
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
# Aantal metingen per apparaat om het snelste te kiezen (de eerste is opwarmen en telt niet mee)
METINGEN = 3


class Detector:
    def __init__(self) -> None:
        core = ov.Core()
        model = core.read_model(str(files("cloaky.modellen").joinpath(MODEL)))
        # Alle beschikbare apparaten (iGPU en CPU) meten; het snelste wint. Zo werkt dit op elke
        # pc zonder aannames over welke van de twee sneller is, en valt het vanzelf terug op de CPU.
        kandidaten = []
        for naam in ("GPU", "CPU"):
            if naam not in core.available_devices:
                continue
            try:
                gecompileerd = core.compile_model(model, naam, {"PERFORMANCE_HINT": "LATENCY"})
            except RuntimeError:
                # Defecte of ontbrekende driver: dit apparaat valt af
                continue
            kandidaten.append((_meet(gecompileerd), naam, gecompileerd))
        if not kandidaten:
            raise RuntimeError(teksten.FOUT_GEEN_CPU)
        duur, naam, self._model = min(kandidaten, key=lambda k: k[0])
        self.apparaat = (
            f"{naam}: {core.get_property(naam, 'FULL_DEVICE_NAME')}, {duur * 1000:.0f} ms"
        )

    def detecteer(self, beeld: Beeld) -> list[Persoon]:
        """Alle personen in het beeld, in pixels van het originele frame."""
        hoogte, breedte = beeld.shape[:2]
        personen = []
        for x, y, tegel in _tegels(beeld):
            for persoon in self._detecteer_tegel(tegel):
                persoon = persoon.verschuif(x, y)
                if not _afgesneden(
                    persoon.box, x, y, tegel.shape[1], tegel.shape[0], breedte, hoogte
                ):
                    personen.append(persoon)
        return _ontdubbel(personen)

    def _detecteer_tegel(self, beeld: Beeld) -> list[Persoon]:
        """Eén keer het model op een (tegel van een) beeld."""
        hoogte, breedte = beeld.shape[:2]
        schaal = INVOER / max(hoogte, breedte)
        b, h = round(breedte * schaal), round(hoogte * schaal)
        canvas = np.full((INVOER, INVOER, 3), GRIJS, np.uint8)
        # Beeld gecentreerd op het canvas; (dx, dy) is de grijze rand links en boven
        dx, dy = (INVOER - b) // 2, (INVOER - h) // 2
        canvas[dy : dy + h, dx : dx + b] = cv2.resize(beeld, (b, h), interpolation=cv2.INTER_AREA)
        # Uitvoer (1000, 57): x1 y1 x2 y2 zekerheid klasse + 17 punten x (x, y, zekerheid)
        uit = self._model(_invoer(canvas))[0][0]
        personen = []
        for rij in uit[uit[:, 4] >= MIN_ZEKERHEID]:
            punten = rij[6:].reshape(AANTAL_PUNTEN, 3).copy()
            if (punten[:, 2] >= MIN_PUNT).sum() < MIN_ZICHTBAAR:
                continue
            punten[:, :2] = (punten[:, :2] - (dx, dy)) / schaal
            x1, y1, x2, y2 = (rij[:4] - (dx, dy, dx, dy)) / schaal
            box = Box(x1, y1, x2, y2).begrens(breedte, hoogte)
            personen.append(Persoon(box, punten, float(rij[4])))
        return personen


def _invoer(canvas: Beeld) -> np.ndarray:
    """BGR naar RGB, HWC naar NCHW, 0-255 naar 0-1."""
    return canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255


def _meet(model: ov.CompiledModel) -> float:
    """Gemiddelde seconden per detectie op een leeg beeld (na één opwarmronde)."""
    invoer = _invoer(np.full((INVOER, INVOER, 3), GRIJS, np.uint8))
    model(invoer)
    start = perf_counter()
    for _ in range(METINGEN):
        model(invoer)
    return (perf_counter() - start) / METINGEN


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
