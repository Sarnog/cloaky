"""Analyse: de pijplijn verwerkt alle frames in volgorde en kan annuleren."""

from collections.abc import Sequence
from concurrent.futures import Future
from pathlib import Path
from typing import cast

import numpy as np

from cloaky.kern.analyse import analyseer
from cloaky.kern.bron import Beeld
from cloaky.kern.detector import Detector
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon
from tests.conftest import AANTAL


class NepDetector:
    """Vindt in elk beeld één persoon op vaste plek; geen model nodig."""

    parallel = 2
    apparaat = "Nep"

    tegelduur = 0.0
    laatste_tegels = 1

    def indienen(
        self, beeld: Beeld, gebieden: Sequence[Box] | None = None
    ) -> Future[list[Persoon]]:
        punten = np.zeros((AANTAL_PUNTEN, 3), np.float32)
        klaar: Future[list[Persoon]] = Future()
        klaar.set_result([Persoon(Box(10, 10, 60, 120), punten, 0.9)])
        return klaar


DETECTOR = cast(Detector, NepDetector())


def test_alle_frames_krijgen_dezelfde_persoon(video: Path) -> None:
    analyse = analyseer(video, DETECTOR, 2, lambda *_: True)
    assert analyse is not None
    assert sorted(analyse.per_frame)[:AANTAL] == list(range(AANTAL))
    assert analyse.bereiken()[1][0] == 0
    assert len(analyse.bereiken()) == 1


def test_annuleren_geeft_niets_terug(video: Path) -> None:
    assert analyseer(video, DETECTOR, 1, lambda gedaan, _: gedaan < 3) is None
