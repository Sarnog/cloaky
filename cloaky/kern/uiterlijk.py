"""Uiterlijk van een persoon (kleuren van kleding): om iemand te herkennen die terugkomt.

Bewust licht: een kleurenverdeling van romp en benen, geen extra model, zodat het ook op een
eenvoudige pc geen merkbare rekentijd kost. Het blijft een hulpmiddel: alleen heel gelijkende
kleding telt, en een koppeling deelt alleen het id, het blurt niets tussen de twee verschijningen.
"""

import cv2
import numpy as np

from cloaky.kern.bron import Beeld
from cloaky.kern.typen import Box

# Voor de berekening wordt het beeld tot deze breedte verkleind (geheugen en rekentijd)
KLEIN_BREEDTE = 480
# Aandeel van de boxhoogte waarin de romp en de benen zitten, en het middelste deel van de breedte
ROMP = (0.2, 0.55)
BENEN = (0.55, 0.9)
MIDDEN = (0.2, 0.8)
# Kleurbakjes: tint, verzadiging en helderheid
BAKJES = (12, 4, 3)
# Een persoon kleiner dan dit (pixels hoog, in het verkleinde beeld) heeft te weinig kleur
MIN_HOOGTE = 12


def verklein(beeld: Beeld) -> tuple[Beeld, float]:
    """Het beeld op KLEIN_BREEDTE (of kleiner laten) en de gebruikte schaal."""
    schaal = min(1.0, KLEIN_BREEDTE / beeld.shape[1])
    if schaal == 1.0:
        return beeld, 1.0
    klein = cv2.resize(beeld, None, fx=schaal, fy=schaal, interpolation=cv2.INTER_AREA)
    return np.asarray(klein, np.uint8), schaal


def handtekening(klein: Beeld, box: Box, schaal: float) -> np.ndarray | None:
    """Kleurenverdeling van romp en benen (som 1), of None als de persoon te klein is."""
    hoogte, breedte = klein.shape[:2]
    x1, y1, x2, y2 = (v * schaal for v in (box.x1, box.y1, box.x2, box.y2))
    if y2 - y1 < MIN_HOOGTE:
        return None
    delen = []
    for boven, onder in (ROMP, BENEN):
        a, b = round(y1 + boven * (y2 - y1)), round(y1 + onder * (y2 - y1))
        c, d = round(x1 + MIDDEN[0] * (x2 - x1)), round(x1 + MIDDEN[1] * (x2 - x1))
        uitsnede = klein[max(a, 0) : min(b, hoogte), max(c, 0) : min(d, breedte)]
        if uitsnede.size == 0:
            return None
        hsv = cv2.cvtColor(uitsnede, cv2.COLOR_BGR2HSV)
        histogram = cv2.calcHist([hsv], [0, 1, 2], None, BAKJES, [0, 180, 0, 256, 0, 256])
        delen.append(histogram.ravel() / max(histogram.sum(), 1))
    return np.concatenate(delen).astype(np.float32) / 2


def afstand(a: np.ndarray, b: np.ndarray) -> float:
    """0 = dezelfde kleuren, 1 = niets gemeen (Bhattacharyya)."""
    return float(cv2.compareHist(a, b, cv2.HISTCMP_BHATTACHARYYA))
