"""Bewegingsdetectie: waar gebeurt er iets, zodat het model daar op volle resolutie kan kijken."""

import cv2
import numpy as np

from cloaky.kern.bron import Beeld
from cloaky.kern.typen import Box

# Het beeld wordt voor deze analyse tot deze breedte verkleind: snel, en klein genoeg om ruis
# (pixelfluctuatie) weg te middelen
ANALYSE_BREEDTE = 320
# Een bewegend vlek moet minstens zoveel pixels (in het verkleinde beeld) groot zijn
MIN_OPPERVLAK = 6
# Marge rondom een bewegend vlek, als fractie van zijn afmetingen
MARGE = 0.5


class Beweging:
    """Leert de achtergrond van een vaste camera en meldt wat daar niet bij hoort."""

    def __init__(self) -> None:
        self._achtergrond = cv2.createBackgroundSubtractorMOG2(
            history=150, varThreshold=32, detectShadows=False
        )

    def gebieden(self, beeld: Beeld) -> list[Box]:
        """Gebieden met beweging in pixels; roep dit elk frame aan, het model leert mee."""
        hoogte, breedte = beeld.shape[:2]
        schaal = breedte / ANALYSE_BREEDTE
        klein = cv2.resize(
            beeld, (ANALYSE_BREEDTE, round(hoogte / schaal)), interpolation=cv2.INTER_AREA
        )
        masker = self._achtergrond.apply(klein)
        # Dichtbij elkaar liggende stukken (een lopend lichaam) tot één vlek samenvoegen
        masker = cv2.dilate(masker, np.ones((3, 3), np.uint8), iterations=2)
        contouren, _ = cv2.findContours(masker, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        gebieden = []
        for contour in contouren:
            x, y, b, h = cv2.boundingRect(contour)
            if b * h >= MIN_OPPERVLAK:
                gebieden.append(
                    Box(x * schaal, y * schaal, (x + b) * schaal, (y + h) * schaal).vergroot(MARGE)
                )
        return gebieden
