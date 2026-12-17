"""Automatisch onthouden: analyse en keuzes komen terug, ook na een update."""

import os
import time
from pathlib import Path

import numpy as np

from cloaky.kern import geheugen
from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus
from cloaky.kern.project import Werk
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def _werk(pad: Path) -> Werk:
    persoon = Persoon(Box(1, 2, 30, 40), np.zeros((AANTAL_PUNTEN, 3), np.float32), 0.9)
    analyse = Analyse({3: {1: persoon}}, "CPU")
    return Werk(pad, pad.name, analyse, {1: Modus.GEZICHT}, namen={1: "Jan"})


def test_werk_komt_terug_ook_na_verplaatsen(video: Path, tmp_path: Path) -> None:
    geheugen.onthoud(_werk(video))
    kopie = tmp_path / "elders.mp4"
    kopie.write_bytes(video.read_bytes())
    os.utime(kopie, ns=(video.stat().st_atime_ns, video.stat().st_mtime_ns))
    werk = geheugen.herstel(kopie)
    assert werk is not None and werk.pad == kopie
    assert (werk.namen, werk.afwijkend) == ({1: "Jan"}, {1: Modus.GEZICHT})
    assert werk.analyse is not None and 1 in werk.analyse.per_frame[3]


def test_gewijzigde_video_of_leeg_werk_geeft_niets(video: Path) -> None:
    geheugen.onthoud(Werk(video, video.name))
    assert geheugen.herstel(video) is None
    geheugen.onthoud(_werk(video))
    video.write_bytes(video.read_bytes() + b"x")
    assert geheugen.herstel(video) is None


def test_andere_inhoud_met_zelfde_grootte_en_tijd_geeft_niets(tmp_path: Path) -> None:
    # Groot genoeg dat de stukken niet overlappen; wijziging ver van begin en eind
    video = tmp_path / "groot.mp4"
    video.write_bytes(bytes(4 * 1024 * 1024))
    geheugen.onthoud(_werk(video))
    status = video.stat()
    with video.open("r+b") as f:
        # In een van de gelezen stukken in het midden (stuk 16 van 32)
        f.seek((4 * 1024 * 1024 - geheugen.MONSTER_BYTES) * 16 // 31)
        f.write(b"x")
    os.utime(video, ns=(status.st_atime_ns, status.st_mtime_ns))
    assert geheugen.herstel(video) is None


def test_onleesbaar_bestand_wordt_opgeruimd(video: Path) -> None:
    geheugen.onthoud(_werk(video))
    (bestand,) = geheugen._map().iterdir()
    bestand.write_bytes(b"kapot")
    assert geheugen.herstel(video) is None
    assert not bestand.exists()


def test_ongebruikt_werk_verloopt(video: Path, tmp_path: Path) -> None:
    geheugen.onthoud(_werk(video))
    (oud,) = geheugen._map().iterdir()
    lang_geleden = time.time() - (geheugen.BEWAAR_DAGEN + 1) * 86_400
    os.utime(oud, (lang_geleden, lang_geleden))
    ander = tmp_path / "ander.mp4"
    ander.write_bytes(b"abc")
    geheugen.onthoud(_werk(ander))
    assert not oud.exists() and len(list(geheugen._map().iterdir())) == 1
