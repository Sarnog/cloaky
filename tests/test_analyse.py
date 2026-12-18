"""Analyse: de pijplijn verwerkt alle frames in volgorde en kan annuleren."""

from collections.abc import Sequence
from concurrent.futures import Future
from pathlib import Path
from typing import cast

import numpy as np

from cloaky.kern.analyse import _automatische_stap, _verleng, analyseer
from cloaky.kern.bron import Beeld
from cloaky.kern.detector import Detector
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort
from tests.conftest import AANTAL

PLAAT = Soort.KENTEKEN.value  # eerste kenteken-id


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


def _persoon(x: float) -> Persoon:
    return Persoon(Box(x, 10, x + 40, 130), np.zeros((AANTAL_PUNTEN, 3), np.float32), 0.9)


DETECTOR = cast(Detector, NepDetector())


def test_alle_frames_krijgen_dezelfde_persoon(video: Path) -> None:
    analyse = analyseer(video, DETECTOR, 2, lambda *_: True)
    assert analyse is not None
    assert sorted(analyse.per_frame)[:AANTAL] == list(range(AANTAL))
    assert analyse.bereiken()[1][0] == 0
    assert len(analyse.bereiken()) == 1


def test_annuleren_geeft_niets_terug(video: Path) -> None:
    assert analyseer(video, DETECTOR, 1, lambda gedaan, _: gedaan < 3) is None


def test_verleng_laat_bewegende_persoon_door_blijven_lopen() -> None:
    per_frame = {f: {1: _persoon(100 + 10 * f)} for f in range(10, 15)}
    uitgebreid = _verleng(per_frame, marge=3)
    # Drie frames eerder had hij 30 px verder terug gestaan, niet stil op zijn eerste plek
    assert uitgebreid[7][1].box.x1 == 100 + 10 * 10 - 30
    assert uitgebreid[17][1].box.x1 == 100 + 10 * 14 + 30


def test_kentekens_krijgen_eigen_ids_naast_personen(video: Path) -> None:
    class NepKenteken(NepDetector):
        soorten = frozenset({Soort.KENTEKEN})

        def indienen(
            self, beeld: Beeld, gebieden: Sequence[Box] | None = None
        ) -> Future[list[Persoon]]:
            klaar: Future[list[Persoon]] = Future()
            klaar.set_result(
                [
                    Persoon(
                        Box(80, 100, 110, 112),
                        np.zeros((AANTAL_PUNTEN, 3), np.float32),
                        0.9,
                        soort=Soort.KENTEKEN,
                    )
                ]
            )
            return klaar

    analyse = analyseer(video, DETECTOR, 2, lambda *_: True, [cast(Detector, NepKenteken())])
    assert analyse is not None
    # Eén persoon (id 1) en één kenteken (id PLAAT), in elk frame
    assert set(analyse.bereiken()) == {1, PLAAT}
    assert set(analyse.per_frame[0]) == {1, PLAAT}


def test_stuk_analyseren_geeft_het_stuk_plus_tijdsmarge(video: Path) -> None:
    analyse = analyseer(video, DETECTOR, 1, lambda *_: True, bereik=(5, 12))
    assert analyse is not None
    # De persoon staat in frame 5 tot en met 12 en loopt 1 s (10 frames) langer door
    assert analyse.bereiken()[1] == (0, 22)
    assert all(1 in analyse.per_frame[f] for f in range(5, 13))


def test_automatische_stap_blijft_bij_beweging_klein() -> None:
    # Rekentijd van 4 frames per frame: in rust om de 6 (maximum), bij beweging om de 2
    assert _automatische_stap(4.0, beweging=False) == 6
    assert _automatische_stap(4.0, beweging=True) == 2
    # Een snelle pc detecteert in elk geval op elk frame
    assert _automatische_stap(0.1, beweging=True) == 1
