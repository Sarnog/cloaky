"""Losse frames voor de voorvertoning in de browser."""

import threading
from collections.abc import Generator, Iterator
from pathlib import Path

import cv2
import numpy as np

from cloaky.kern.bron import Beeld, Bron
from cloaky.kern.sense import open_bron

# JPEG-kwaliteit van de voorvertoning: scherp genoeg om een masker op te tekenen, zo klein mogelijk
JPEG_KWALITEIT = 82
# Frames overslaan bij snel afspelen: een grotere stap dan dit telt als een sprong
MAX_STAP = 64


class Beeldlezer:
    """Een geopende video die frames op afroep levert.

    Een decoder mag maar door één thread tegelijk gebruikt worden (een gedeelde decoder gaf
    eerder een crash), daarom staat alles achter een slot. Vraagt de pagina frames in een vast
    ritme (afspelen vooruit of achteruit, op elke snelheid), dan loopt dezelfde decodeerloop
    gewoon door; anders kost een sprong een nieuwe zoektocht naar het dichtstbijzijnde
    sleutelframe.
    """

    def __init__(self, pad: Path) -> None:
        self._bron: Bron = open_bron(pad)
        self._slot = threading.Lock()
        self._loop: Iterator[tuple[int, Beeld]] | None = None
        # Het frame dat de lopende loop nu moet leveren, en de stap (negatief: achteruit)
        self._verwacht = -1
        self._stap = 1
        self._laatste = 0
        self.breedte, self.hoogte = self._bron.breedte, self._bron.hoogte
        self.fps, self.aantal = self._bron.fps, self._bron.aantal

    def frame(self, nummer: int) -> Beeld | None:
        """Het frame, of None als het buiten de video valt."""
        with self._slot:
            if self._loop is None or nummer != self._verwacht:
                self._nieuwe_loop(nummer)
            item = next(self._loop or iter(()), None)
            if item is None:
                self._stop_loop()
                return None
            self._laatste = item[0]
            self._verwacht = item[0] + self._stap
            return item[1]

    def sluit(self) -> None:
        with self._slot:
            self._stop_loop()
            self._bron.sluit()

    def _nieuwe_loop(self, nummer: int) -> None:
        """Begint bij `nummer`, met de stap en richting van het ritme waarin gevraagd wordt."""
        self._stop_loop()
        verschil = nummer - self._laatste
        self._stap = verschil if 0 < abs(verschil) <= MAX_STAP else 1
        stap = abs(self._stap)
        self._loop = (
            self._bron.frames(nummer, stap)
            if self._stap > 0
            else self._bron.achteruit(nummer, stap)
        )

    def _stop_loop(self) -> None:
        """Sluit de lopende loop; een achteruit-loop heeft een eigen thread die moet stoppen."""
        if isinstance(self._loop, Generator):
            self._loop.close()
        self._loop, self._verwacht = None, -1


def als_jpeg(beeld: Beeld, breedte: int) -> bytes:
    """Het beeld verkleind tot hooguit `breedte` pixels breed, als JPEG."""
    if beeld.shape[1] > breedte:
        hoogte = round(beeld.shape[0] * breedte / beeld.shape[1])
        beeld = np.asarray(
            cv2.resize(beeld, (breedte, hoogte), interpolation=cv2.INTER_AREA), np.uint8
        )
    gelukt, jpeg = cv2.imencode(".jpg", beeld, [cv2.IMWRITE_JPEG_QUALITY, JPEG_KWALITEIT])
    if not gelukt:
        raise RuntimeError("JPEG maken mislukt")
    return bytes(jpeg)
