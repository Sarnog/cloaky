"""Video lezen via FFmpeg (PyAV): opeenvolgend (analyse, export) en springend (voorvertoning)."""

from abc import ABC, abstractmethod
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractContextManager
from fractions import Fraction
from pathlib import Path
from typing import Self

import av
import numpy as np
import numpy.typing as npt

from cloaky.kern.draad import vooruit_lezen
from cloaky.kern.hardware import frames_in_budget

Beeld = npt.NDArray[np.uint8]
# Zoveel frames leest de decodeerthread hooguit vooruit (minder bij weinig geheugen)
VOORUIT = 6
# Dit deel van het geheugen mag de voor-decodeerbuffer vullen; achteruit afspelen decodeert
# brokken van zoveel frames tegelijk, met een kleiner deel
DEEL_VOORUIT = 8
DEEL_BROK = 32
MIN_BROK = 4
MAX_BROK = 60
# Het eerste brok bij achteruit afspelen is klein, zodat het beeld direct beweegt
START_BROK = 6


def naar_beeld(frame: av.VideoFrame) -> Beeld:
    """Een gedecodeerd frame als BGR-array."""
    return np.asarray(frame.to_ndarray(format="bgr24"), np.uint8)


class Bron(ABC):
    """Een videobron met constante fps; frames zijn BGR-arrays genummerd vanaf 0."""

    fps: float
    breedte: int
    hoogte: int
    aantal: int

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.sluit()

    @abstractmethod
    def sluit(self) -> None: ...

    @abstractmethod
    def frames(self, start: int = 0, stap: int = 1) -> Iterator[tuple[int, Beeld]]:
        """Levert (nummer, beeld) vanaf frame `start`; springt eerst naar de keyframe ervoor.

        Bij `stap` > 1 komt alleen elk `stap`-de frame (start, start + stap, ...) terug: de rest
        wordt wel gedecodeerd maar niet omgezet, wat bij snel afspelen veel tijd scheelt. Het
        laatste frame van de video komt altijd mee, ook als het niet op de stap valt.
        """

    def achteruit(self, start: int, stap: int = 1) -> Iterator[tuple[int, Beeld]]:
        """Levert (nummer, beeld) van `start` terug naar frame 0, elk `stap`-de frame.

        Video decodeert alleen vooruit: daarom wordt telkens een brok frames vooruit gedecodeerd
        en omgekeerd getoond, terwijl het volgende brok op een eigen thread alvast klaarkomt.
        Zo loopt achteruit even vloeiend als vooruit. Sluit de generator (`close`) voordat de bron
        voor iets anders wordt gebruikt: dan stopt die thread.
        """
        grootte = frames_in_budget(self._framebytes, DEEL_BROK, MIN_BROK, MAX_BROK)

        def eerste(eind: int, n: int) -> int:
            # De te tonen frames van een brok liggen op eind, eind - stap, ...; het laagste is >= 0
            return max(eind - (n - 1) * stap, eind % stap)

        def brok(eind: int, n: int) -> list[tuple[int, Beeld]]:
            begin = eerste(eind, n)
            frames = []
            for item in self.frames(begin, stap):
                if item[0] > eind:
                    break
                frames.append(item)
            return frames[::-1]

        with ThreadPoolExecutor(1) as uitvoerder:
            eind = min(start, self.aantal - 1)
            n = min(START_BROK, grootte)
            volgende = uitvoerder.submit(brok, eind, n) if eind >= 0 else None
            laagste = None
            while volgende:
                huidig = volgende.result()
                eind = eerste(eind, n) - stap
                n = grootte
                volgende = uitvoerder.submit(brok, eind, n) if eind >= 0 else None
                yield from huidig
                laagste = huidig[-1][0] if huidig else laagste
            # Het eerste frame van de video komt altijd mee, ook als het niet op de stap valt
            if laagste and (begin := self.frame(0)) is not None:
                yield 0, begin

    def vooruit(self, start: int = 0) -> AbstractContextManager[Iterator[tuple[int, Beeld]]]:
        """Zoals `frames`, maar decodeert op een eigen thread vooruit.

        Decoderen en verwerken overlappen zo, in plaats van op elkaar te wachten. Bij verlaten van
        het blok stopt de thread eerst, zodat de video veilig gesloten kan worden.
        """
        diepte = frames_in_budget(self._framebytes, DEEL_VOORUIT, 2, VOORUIT)
        return vooruit_lezen(self.frames(start), diepte)

    @property
    def _framebytes(self) -> int:
        """Geheugen van één gedecodeerd frame (BGR)."""
        return self.breedte * self.hoogte * 3

    def frame(self, nummer: int) -> Beeld | None:
        """Eén los frame, of None als het buiten de video valt."""
        return next((beeld for _, beeld in self.frames(nummer)), None)


class Videobron(Bron):
    """Eén geopend videobestand (MP4, AVI, ...)."""

    def __init__(self, pad: Path) -> None:
        self._container = av.open(str(pad))
        self._stroom = self._container.streams.video[0]
        # Meerdere threads in de decoder: scheelt veel bij grote opnamen
        self._stroom.thread_type = "AUTO"
        self.fps = float(self._stroom.average_rate or Fraction(25))
        self.breedte = self._stroom.codec_context.width
        self.hoogte = self._stroom.codec_context.height
        lengte = float(self._container.duration or 0) / av.time_base
        self.aantal = self._stroom.frames or round(lengte * self.fps)

    def sluit(self) -> None:
        self._container.close()

    def frames(self, start: int = 0, stap: int = 1) -> Iterator[tuple[int, Beeld]]:
        """Levert (nummer, beeld) vanaf frame `start`; springt eerst naar de keyframe ervoor."""
        # Altijd zoeken, ook naar het begin: anders gaat het decoderen verder waar een eerdere
        # aanroep gebleven was en "terug naar het begin" levert het verkeerde frame
        self._container.seek(round(start / self.fps / self._stroom.time_base), stream=self._stroom)
        nummer: int | None = None
        overgeslagen: tuple[int, av.VideoFrame] | None = None
        for frame in self._container.decode(self._stroom):
            # Na een sprong bepaalt de tijdstempel waar we zijn; daarna tellen we gewoon door
            nummer = round((frame.time or 0) * self.fps) if nummer is None else nummer + 1
            if nummer >= start and (nummer - start) % stap == 0:
                overgeslagen = None
                yield nummer, naar_beeld(frame)
            elif nummer >= start:
                overgeslagen = nummer, frame
        if overgeslagen:
            yield overgeslagen[0], naar_beeld(overgeslagen[1])
