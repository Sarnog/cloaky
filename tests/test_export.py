"""Export: het origineel wordt nooit overschreven."""

from pathlib import Path

import pytest

from cloaky import teksten
from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.export import exporteer


def test_export_naar_bronbestand_wordt_geweigerd(video: Path) -> None:
    grootte = video.stat().st_size
    with pytest.raises(ValueError, match=teksten.FOUT_EXPORT_ZELFDE):
        exporteer(video, video, Analyse({}, "CPU"), set(), Modus.GEZICHT, lambda *_: True)
    assert video.stat().st_size == grootte
