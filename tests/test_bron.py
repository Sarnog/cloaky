"""Videobron: opeenvolgend lezen en springen naar een frame."""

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
