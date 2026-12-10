"""Project bewaren en heropenen: alles komt terug zoals het was."""

from pathlib import Path

import numpy as np
import pytest

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.masker import Masker, Vorm
from cloaky.kern.project import Project, Werk, bewaar, laad
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def test_project_komt_ongewijzigd_terug(tmp_path: Path) -> None:
    punten = np.random.default_rng(0).random((AANTAL_PUNTEN, 3)).astype(np.float32)
    analyse = Analyse({3: {1: Persoon(Box(1, 2, 30, 40), punten, 0.8)}, 4: {}}, "CPU")
    werk = Werk(
        tmp_path / "a.mp4",
        "a.mp4",
        analyse,
        {1: Modus.GEZICHT},
        [Masker(Vorm.VEELHOEK, {5: ((1.0, 2.0), (3.0, 4.0), (5.0, 1.0))}, 2, 9, False, "hek")],
        {1: frozenset({7, 20})},
        {1: "Jan"},
    )
    pad = tmp_path / "p.cloaky"
    bewaar(Project([werk], ["Cam 1"], Modus.GEEN, True), pad)
    terug = laad(pad)
    assert (terug.camera_namen, terug.standaard, terug.achtergrond) == (["Cam 1"], Modus.GEEN, True)
    w = terug.werken[0]
    assert (w.pad, w.afwijkend, w.wissels, w.namen) == (
        werk.pad,
        werk.afwijkend,
        werk.wissels,
        werk.namen,
    )
    assert w.maskers == werk.maskers
    assert w.analyse is not None and w.analyse.apparaat == "CPU"
    persoon = w.analyse.per_frame[3][1]
    assert persoon.box == Box(1, 2, 30, 40) and np.allclose(persoon.punten, punten)
    assert w.analyse.per_frame.get(4, {}) == {}


def test_geen_project_geeft_nette_fout(tmp_path: Path) -> None:
    kapot = tmp_path / "x.cloaky"
    kapot.write_bytes(b"geen project")
    with pytest.raises(ValueError, match="geen geldig Cloaky-project"):
        laad(kapot)
