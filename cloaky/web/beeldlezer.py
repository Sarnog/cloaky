"""Losse frames voor de voorvertoning in de browser."""

import threading
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from cloaky.kern.bron import Beeld, Bron
from cloaky.kern.sense import open_bron

# JPEG-kwaliteit van de voorvertoning: scherp genoeg om een masker op te tekenen, zo klein mogelijk
JPEG_KWALITEIT = 82


class Beeldlezer:
    """Een geopende video die frames op afroep levert.

    Een decoder mag maar door één thread tegelijk gebruikt worden (een gedeelde decoder gaf
    eerder een crash), daarom staat alles achter een slot. Volgt de vraag het vorige frame op
    (afspelen, een stap vooruit), dan gaat de decodeerloop gewoon door; springen kost een
    nieuwe zoektocht naar het dichtstbijzijnde sleutelframe.
    """

    def __init__(self, pad: Path) -> None:
        self._bron: Bron = open_bron(pad)
        self._slot = threading.Lock()
        self._loop: Iterator[tuple[int, Beeld]] | None = None
        self._laatste = -2
        self.breedte, self.hoogte = self._bron.breedte, self._bron.hoogte
        self.fps, self.aantal = self._bron.fps, self._bron.aantal

    def frame(self, nummer: int) -> Beeld | None:
        """Het frame, of None als het buiten de video valt."""
        with self._slot:
            if self._loop is None or nummer != self._laatste + 1:
                self._loop = iter(self._bron.frames(nummer))
            item = next(self._loop, None)
            self._laatste = item[0] if item else -2
            return item[1] if item else None

    def sluit(self) -> None:
        with self._slot:
            self._bron.sluit()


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
