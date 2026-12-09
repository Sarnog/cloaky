"""Video lezen via FFmpeg (PyAV): opeenvolgend (analyse, export) en springend (voorvertoning)."""

from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path

import av
import numpy as np
import numpy.typing as npt

Beeld = npt.NDArray[np.uint8]


class Videobron:
    """Eén geopend videobestand; frames zijn BGR-arrays genummerd vanaf 0 (constante fps)."""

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

    def __enter__(self) -> "Videobron":
        return self

    def __exit__(self, *_: object) -> None:
        self.sluit()

    def sluit(self) -> None:
        self._container.close()

    def frames(self, start: int = 0) -> Iterator[tuple[int, Beeld]]:
        """Levert (nummer, beeld) vanaf frame `start`; springt eerst naar de keyframe ervoor."""
        if start:
            self._container.seek(
                round(start / self.fps / self._stroom.time_base), stream=self._stroom
            )
        nummer: int | None = None
        for frame in self._container.decode(self._stroom):
            # Na een sprong bepaalt de tijdstempel waar we zijn; daarna tellen we gewoon door
            nummer = round((frame.time or 0) * self.fps) if nummer is None else nummer + 1
            if nummer >= start:
                yield nummer, np.asarray(frame.to_ndarray(format="bgr24"), np.uint8)

    def frame(self, nummer: int) -> Beeld | None:
        """Eén los frame, of None als het buiten de video valt."""
        return next((beeld for _, beeld in self.frames(nummer)), None)
