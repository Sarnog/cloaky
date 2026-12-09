"""YOLO26n-pose via OpenVINO: per frame alle personen met lichaamspunten."""

from importlib.resources import files

import cv2
import numpy as np
import openvino as ov

from cloaky.kern.bron import Beeld
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon

MODEL = "yolo26n-pose.xml"
# Het model is op 640x640 geëxporteerd; andere formaten krijgen grijze randen (letterbox)
INVOER = 640
GRIJS = 114
MIN_ZEKERHEID = 0.3
# Eerst de iGPU, bij een fout of zonder iGPU de CPU; AUTO regelt de terugval zelf
VOORKEUR = "AUTO:GPU,CPU"


class Detector:
    def __init__(self) -> None:
        core = ov.Core()
        model = core.read_model(str(files("cloaky.modellen").joinpath(MODEL)))
        try:
            self._model = core.compile_model(model, VOORKEUR)
        except RuntimeError:
            # Defecte of ontbrekende GPU-driver: dan liever traag dan niet
            self._model = core.compile_model(model, "CPU")
        # Het apparaat dat echt rekent, bv. "GPU" of "CPU"; AUTO kan dat per model anders kiezen
        self.apparaat = ", ".join(self._model.get_property("EXECUTION_DEVICES"))

    def detecteer(self, beeld: Beeld) -> list[Persoon]:
        """Alle personen in het beeld, in pixels van het originele frame."""
        hoogte, breedte = beeld.shape[:2]
        schaal = INVOER / max(hoogte, breedte)
        b, h = round(breedte * schaal), round(hoogte * schaal)
        canvas = np.full((INVOER, INVOER, 3), GRIJS, np.uint8)
        # Beeld gecentreerd op het canvas; (dx, dy) is de grijze rand links en boven
        dx, dy = (INVOER - b) // 2, (INVOER - h) // 2
        canvas[dy : dy + h, dx : dx + b] = cv2.resize(beeld, (b, h), interpolation=cv2.INTER_AREA)
        # BGR naar RGB, HWC naar NCHW, 0-255 naar 0-1
        invoer = canvas[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
        # Uitvoer (1000, 57): x1 y1 x2 y2 zekerheid klasse + 17 punten x (x, y, zekerheid)
        uit = self._model(invoer)[0][0]
        personen = []
        for rij in uit[uit[:, 4] >= MIN_ZEKERHEID]:
            punten = rij[6:].reshape(AANTAL_PUNTEN, 3).copy()
            punten[:, :2] = (punten[:, :2] - (dx, dy)) / schaal
            x1, y1, x2, y2 = (rij[:4] - (dx, dy, dx, dy)) / schaal
            personen.append(Persoon(Box(x1, y1, x2, y2).begrens(breedte, hoogte), punten))
        return personen
