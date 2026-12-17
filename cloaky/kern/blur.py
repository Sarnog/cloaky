"""Onherkenbaar maken: grove pixelatie van een gezicht (ellips), een persoon of de achtergrond."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum

import cv2
import numpy as np

from cloaky.kern.bron import Beeld
from cloaky.kern.masker import Masker, Punt, Vorm
from cloaky.kern.typen import HOOFDPUNTEN, Box, Persoon, Soort, soort_van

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


class Sterkte(Enum):
    """Hoe grof er geblurd wordt: het aantal blokken over de grootste afmeting (0 = zwart)."""

    FIJN = 12
    NORMAAL = BLOKKEN
    STERK = 3
    ZWART = 0


class Modus(Enum):
    GEEN = "geen"
    GEZICHT = "gezicht"
    PERSOON = "persoon"


@dataclass(frozen=True)
class Blurkeuze:
    """Wat er geblurd wordt: een standaard per soort, met uitzonderingen per id."""

    # De standaard voor personen; de andere soorten hebben alleen blur of niet (zie `soorten`)
    standaard: Modus = Modus.PERSOON
    afwijkend: Mapping[int, Modus] = field(default_factory=dict)
    # Omkeren: het hele beeld wordt geblurd, behalve personen die niet volledig geblurd moeten zijn
    achtergrond: bool = False
    # Handmatige maskers, voor wat het model niet automatisch vindt
    maskers: Sequence[Masker] = ()
    sterkte: Sterkte = Sterkte.NORMAAL

    # Per persoon-id de frames waar de blur wisselt: aan, uit bij het eerste frame, weer aan bij het
    # tweede, enzovoort. Zo houdt een persoon een stuk zonder blur terwijl het spoor doorloopt.
    wissels: Mapping[int, frozenset[int]] = field(default_factory=dict)
    # Per andere soort (kenteken, fiets, ...) of die geblurd wordt; ontbreekt een soort, dan wel
    soorten: Mapping[Soort, bool] = field(default_factory=dict)

    def modus(self, persoon_id: int, frame: int) -> Modus:
        """De blurmodus van een persoon in dit frame (Geen als de blur daar is uitgezet)."""
        uit = sum(w <= frame for w in self.wissels.get(persoon_id, ())) % 2 == 1
        if uit:
            return Modus.GEEN
        soort = soort_van(persoon_id)
        if soort is Soort.PERSOON:
            return self.afwijkend.get(persoon_id, self.standaard)
        # Van een kenteken of voertuig is geen gezicht te blurren: alleen blur of niet
        modus = self.afwijkend.get(persoon_id)
        if modus is None:
            return Modus.PERSOON if self.soorten.get(soort, True) else Modus.GEEN
        return Modus.PERSOON if modus is Modus.GEZICHT else modus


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


@dataclass(frozen=True)
class _Gebied:
    """Een stuk beeld dat geblurd of juist scherp gehouden wordt."""

    box: Box
    vorm: Vorm = Vorm.RECHTHOEK
    # Hoekpunten van een veelhoek, in pixels van het frame
    punten: tuple[Punt, ...] = ()
    marge: float = MARGE


def blur_frame(
    beeld: Beeld, personen: Mapping[int, Persoon], keuze: Blurkeuze, nummer: int = 0
) -> Beeld:
    """Pixeleert het beeld volgens de keuze (op een kopie) en geeft het resultaat terug; is er
    niets te blurren, dan komt het beeld zelf terug (geen kopie van een heel frame).

    `personen` is per persoon-id de persoon in dit frame, `nummer` het framenummer voor de
    maskers. Met `keuze.achtergrond` gaat het hele beeld eerst op slot en komt alleen scherp terug
    wat is vrijgesteld. Vrijstellingen gaan voor alle blur, zodat bij overlap de blur wint.
    """
    blur: list[_Gebied] = []
    vrij: list[_Gebied] = []
    for i, persoon in personen.items():
        modus = keuze.modus(i, nummer)
        lichaam = _Gebied(persoon.box)
        if modus is Modus.PERSOON:
            blur.append(lichaam)
        else:
            vrij.append(lichaam)
            if modus is Modus.GEZICHT:
                blur.append(_Gebied(hoofdbox(persoon), Vorm.ELLIPS))
    for masker in keuze.maskers:
        if masker.actief(nummer):
            punten = masker.punten_op(nummer)
            xs, ys = [p[0] for p in punten], [p[1] for p in punten]
            gebied = _Gebied(Box(min(xs), min(ys), max(xs), max(ys)), masker.vorm, punten, 0.0)
            (blur if masker.blurren else vrij).append(gebied)
    if not (blur or keuze.achtergrond):
        return beeld
    resultaat = beeld.copy()
    hoogte, breedte = beeld.shape[:2]
    if keuze.achtergrond:
        _toepas(
            resultaat, beeld, _Gebied(Box(0, 0, breedte, hoogte), marge=0.0), BLOKKEN_ACHTERGROND
        )
        for gebied in vrij:
            _toepas(resultaat, beeld, gebied, None)
    for gebied in blur:
        _toepas(resultaat, beeld, gebied, keuze.sterkte.value)
    return resultaat


def _toepas(doel: Beeld, bron: Beeld, gebied: _Gebied, blokken: int | None) -> None:
    """Zet het gebied uit `bron` in `doel`: grof gepixeld, zwart bij 0 blokken, of ongewijzigd
    bij `blokken` None."""
    hoogte, breedte = bron.shape[:2]
    ruim = gebied.box.vergroot(gebied.marge).begrens(breedte, hoogte)
    x1, y1, x2, y2 = round(ruim.x1), round(ruim.y1), round(ruim.x2), round(ruim.y2)
    if x2 <= x1 or y2 <= y1:
        return
    pixels: np.ndarray = bron[y1:y2, x1:x2]
    h, b = pixels.shape[:2]
    if blokken == 0:
        pixels = np.zeros_like(pixels)
    elif blokken:
        blok = max(1, max(h, b) // blokken)
        klein = cv2.resize(
            pixels, (max(1, b // blok), max(1, h // blok)), interpolation=cv2.INTER_AREA
        )
        pixels = cv2.resize(klein, (b, h), interpolation=cv2.INTER_NEAREST)
    if gebied.vorm is Vorm.RECHTHOEK:
        doel[y1:y2, x1:x2] = pixels
        return
    # Ellips of veelhoek: alleen binnen de vorm
    vorm = np.zeros((h, b), np.uint8)
    if gebied.vorm is Vorm.ELLIPS:
        cv2.ellipse(vorm, (b // 2, h // 2), (b // 2, h // 2), 0, 0, 360, 255, -1)
    else:
        hoeken = np.array([(x - x1, y - y1) for x, y in gebied.punten], np.int32)
        cv2.fillPoly(vorm, [hoeken], 255)
    doel[y1:y2, x1:x2][vorm > 0] = pixels[vorm > 0]
