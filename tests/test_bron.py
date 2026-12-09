"""Videobron: opeenvolgend lezen en springen naar een frame."""

import threading
from pathlib import Path

from cloaky.kern.bron import Videobron
from tests.conftest import AANTAL, FPS


def test_leest_alle_frames_in_volgorde(video: Path) -> None:
    with Videobron(video) as bron:
        nummers = [n for n, _ in bron.frames()]
        assert (bron.fps, bron.breedte, bron.hoogte) == (FPS, 320, 240)
    assert nummers == list(range(AANTAL))


def test_springt_naar_frame(video: Path) -> None:
    with Videobron(video) as bron:
        beeld = bron.frame(12)
        assert beeld is not None
        # De witte vlek staat op frame 12 op x = 130..170
        assert beeld[120, 150].min() > 200
        assert beeld[120, 20].max() < 50
        assert bron.frame(AANTAL + 5) is None


def test_vooruit_levert_dezelfde_frames_als_frames(video: Path) -> None:
    with Videobron(video) as bron, bron.vooruit() as frames:
        assert [n for n, _ in frames] == list(range(AANTAL))


def test_vooruit_stopt_direct_bij_verlaten(video: Path) -> None:
    voor = threading.active_count()
    with Videobron(video) as bron:
        with bron.vooruit() as frames:
            next(frames)
        # Het blok is verlaten: de decodeerthread is gestopt en de bron mag gesloten worden
        assert threading.active_count() == voor


def test_terug_naar_het_begin_begint_echt_bij_frame_0(video: Path) -> None:
    with Videobron(video) as bron:
        eerste = bron.frames()
        for _ in range(10):
            next(eerste)
        # Een nieuwe aanroep na gedeeltelijk lezen moet opnieuw bij het begin starten
        assert next(bron.frames())[0] == 0
        assert next(bron.frames(12))[0] == 12
        assert next(bron.frames(0))[0] == 0
