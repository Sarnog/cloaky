"""Onherkenbaar maken: grove pixelatie van een gezicht (ellips) of van de hele persoon."""

from collections.abc import Iterable
from enum import Enum

import cv2
import numpy as np

from cloaky.kern.bron import Beeld
from cloaky.kern.typen import HOOFDPUNTEN, Box, Persoon

# Marge rondom het geblurde gebied, als fractie van de afmetingen
MARGE = 0.15
# Hoofdpunten (neus, ogen, oren) onder deze zekerheid tellen niet mee
MIN_PUNT = 0.3
HOOFD_SPREIDING = 1.6
# Het hoofd is minstens zo groot als dit aandeel van de persoonshoogte
MIN_HOOFD = 0.12
# Het geblurde gebied bestaat uit zoveel grove blokken over zijn langste zijde
BLOKKEN = 8


class Modus(Enum):
    GEZICHT = "gezicht"
    PERSOON = "persoon"


def hoofdbox(persoon: Persoon) -> Box:
    """Box rond het hoofd uit neus, ogen en oren; zonder zichtbare punten (rug) de bovenkant."""
    zichtbaar = persoon.punten[HOOFDPUNTEN][persoon.punten[HOOFDPUNTEN, 2] >= MIN_PUNT]
    box = persoon.box
    # Oren en ogen liggen binnen het hoofd: de spreiding maal HOOFD_SPREIDING is de hoofdbreedte
    breedte = max(
        float(np.ptp(zichtbaar[:, 0])) * HOOFD_SPREIDING if len(zichtbaar) > 1 else 0.0,
        MIN_HOOFD * box.hoogte,
    )
    if len(zichtbaar):
        x, y = (float(c) for c in zichtbaar[:, :2].mean(axis=0))
    else:
        # Rug naar de camera: het hoofd zit onder de bovenrand van de box
        x, y = box.midden[0], box.y1 + breedte / 2
    return Box(x - breedte / 2, y - breedte / 2, x + breedte / 2, y + breedte / 2)


def blur_frame(beeld: Beeld, personen: Iterable[Persoon], modus: Modus) -> Beeld:
    """Pixeleert de personen in het beeld (op een kopie) en geeft het resultaat terug."""
    resultaat = beeld.copy()
    hoogte, breedte = beeld.shape[:2]
    for persoon in personen:
        gebied = hoofdbox(persoon) if modus is Modus.GEZICHT else persoon.box
        ruim = gebied.vergroot(MARGE).begrens(breedte, hoogte)
        x1, y1, x2, y2 = round(ruim.x1), round(ruim.y1), round(ruim.x2), round(ruim.y2)
        if x2 <= x1 or y2 <= y1:
            continue
        deel = resultaat[y1:y2, x1:x2]
        h, b = deel.shape[:2]
        blok = max(1, max(h, b) // BLOKKEN)
        klein = cv2.resize(
            deel, (max(1, b // blok), max(1, h // blok)), interpolation=cv2.INTER_AREA
        )
        pixels = cv2.resize(klein, (b, h), interpolation=cv2.INTER_NEAREST)
        if modus is Modus.PERSOON:
            deel[:] = pixels
        else:
            # Alleen binnen de ellips die in het gebied past
            masker = np.zeros((h, b), np.uint8)
            cv2.ellipse(masker, (b // 2, h // 2), (b // 2, h // 2), 0, 0, 360, 255, -1)
            deel[masker > 0] = pixels[masker > 0]
    return resultaat
