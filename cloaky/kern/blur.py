"""Onherkenbaar maken: grove pixelatie van een gezicht (ellips), een persoon of de achtergrond."""

from collections.abc import Mapping
from dataclasses import dataclass, field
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
BLOKKEN = 6
# Het hele beeld (omgekeerde blur) is zo fijn gepixeld dat de scène herkenbaar blijft, personen niet
BLOKKEN_ACHTERGROND = 40


class Modus(Enum):
    GEEN = "geen"
    GEZICHT = "gezicht"
    PERSOON = "persoon"


@dataclass(frozen=True)
class Blurkeuze:
    """Wat er geblurd wordt: een standaard voor iedereen, met uitzonderingen per persoon-id."""

    standaard: Modus = Modus.PERSOON
    afwijkend: Mapping[int, Modus] = field(default_factory=dict)
    # Omkeren: het hele beeld wordt geblurd, behalve personen die niet volledig geblurd moeten zijn
    achtergrond: bool = False

    def modus(self, persoon_id: int) -> Modus:
        return self.afwijkend.get(persoon_id, self.standaard)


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


def blur_frame(beeld: Beeld, personen: Mapping[int, Persoon], keuze: Blurkeuze) -> Beeld:
    """Pixeleert het beeld volgens de keuze (op een kopie) en geeft het resultaat terug.

    `personen` is per persoon-id de persoon in dit frame. Met `keuze.achtergrond` gaat het hele
    beeld eerst op slot en komen alleen personen zonder volledige blur er weer scherp uit.
    """
    resultaat = beeld.copy()
    hoogte, breedte = beeld.shape[:2]
    if keuze.achtergrond:
        _pixeleer(resultaat, beeld, Box(0, 0, breedte, hoogte), BLOKKEN_ACHTERGROND, False)
    # Eerst alle vrijstellingen, dan alle blur: bij overlappende personen wint altijd de blur,
    # onafhankelijk van de volgorde
    if keuze.achtergrond:
        for i, persoon in personen.items():
            if keuze.modus(i) is not Modus.PERSOON:
                x1, y1, x2, y2 = _rechthoek(persoon.box, breedte, hoogte)
                resultaat[y1:y2, x1:x2] = beeld[y1:y2, x1:x2]
    for i, persoon in personen.items():
        modus = keuze.modus(i)
        if modus is Modus.PERSOON:
            _pixeleer(resultaat, beeld, persoon.box, BLOKKEN, False)
        elif modus is Modus.GEZICHT:
            _pixeleer(resultaat, beeld, hoofdbox(persoon), BLOKKEN, True)
    return resultaat


def _rechthoek(gebied: Box, breedte: int, hoogte: int) -> tuple[int, int, int, int]:
    """Het gebied met marge, afgerond en binnen het beeld, als (x1, y1, x2, y2)."""
    ruim = gebied.vergroot(MARGE).begrens(breedte, hoogte)
    return round(ruim.x1), round(ruim.y1), round(ruim.x2), round(ruim.y2)


def _pixeleer(doel: Beeld, bron: Beeld, gebied: Box, blokken: int, ellips: bool) -> None:
    """Zet een grof gepixeld gebied (met marge) uit `bron` in `doel`, desgewenst als ellips."""
    hoogte, breedte = bron.shape[:2]
    x1, y1, x2, y2 = _rechthoek(gebied, breedte, hoogte)
    if x2 <= x1 or y2 <= y1:
        return
    deel = bron[y1:y2, x1:x2]
    h, b = deel.shape[:2]
    blok = max(1, max(h, b) // blokken)
    klein = cv2.resize(deel, (max(1, b // blok), max(1, h // blok)), interpolation=cv2.INTER_AREA)
    pixels = cv2.resize(klein, (b, h), interpolation=cv2.INTER_NEAREST)
    if ellips:
        # Alleen binnen de ellips die in het gebied past
        masker = np.zeros((h, b), np.uint8)
        cv2.ellipse(masker, (b // 2, h // 2), (b // 2, h // 2), 0, 0, 360, 255, -1)
        doel[y1:y2, x1:x2][masker > 0] = pixels[masker > 0]
    else:
        doel[y1:y2, x1:x2] = pixels
