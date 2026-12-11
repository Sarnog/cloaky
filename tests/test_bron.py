"""Videobron: opeenvolgend lezen en springen naar een frame."""

import threading
from pathlib import Path

import numpy as np
from pytest import MonkeyPatch

from cloaky.kern import bron as bron_module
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


def test_achteruit_levert_alle_frames_omgekeerd(video: Path, monkeypatch: MonkeyPatch) -> None:
    # Kleine brokken, zodat het wisselen tussen brokken ook getest wordt
    monkeypatch.setattr(bron_module, "MIN_BROK", 1)
    monkeypatch.setattr(bron_module, "MAX_BROK", 7)
    with Videobron(video) as bron:
        assert [n for n, _ in bron.achteruit(AANTAL - 1)] == list(range(AANTAL - 1, -1, -1))
        assert [n for n, _ in bron.achteruit(10)] == list(range(10, -1, -1))
        assert list(bron.achteruit(-1)) == []
        # Achteruit en vooruit geven hetzelfde beeld
        achter = dict(bron.achteruit(12))[12]
        vooruit = bron.frame(12)
        assert vooruit is not None and np.array_equal(achter, vooruit)


def test_stap_slaat_frames_over_maar_houdt_begin_en_eind(
    video: Path, monkeypatch: MonkeyPatch
) -> None:
    monkeypatch.setattr(bron_module, "MIN_BROK", 1)
    monkeypatch.setattr(bron_module, "MAX_BROK", 3)
    with Videobron(video) as bron:
        # 20 frames (0..19): met stap 5 vanaf 2 komen 2, 7, 12, 17 en daarna het laatste (19)
        assert [n for n, _ in bron.frames(2, 5)] == [2, 7, 12, 17, 19]
        # Op de stap valt het laatste frame er al in: niet dubbel
        assert [n for n, _ in bron.frames(0, 19)] == [0, 19]
        # Achteruit komt frame 0 altijd als laatste, ook als de stap er niet op uitkomt
        assert [n for n, _ in bron.achteruit(AANTAL - 1, 4)] == [19, 15, 11, 7, 3, 0]
        assert [n for n, _ in bron.achteruit(13, 5)] == [13, 8, 3, 0]
        assert [n for n, _ in bron.achteruit(10, 5)] == [10, 5, 0]
