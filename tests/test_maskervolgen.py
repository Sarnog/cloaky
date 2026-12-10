"""Een masker dat zijn object volgt: sleutelframes schuiven mee met de bewegende vlek."""

from pathlib import Path

from cloaky.kern.bron import Videobron
from cloaky.kern.masker import Masker, Vorm
from cloaky.kern.maskervolgen import STAP, volg_masker
from tests.conftest import AANTAL


def test_masker_volgt_de_bewegende_vlek(video: Path) -> None:
    # De vlek (40x40) begint op x=10 en schuift 10 px per frame naar rechts
    masker = Masker(Vorm.RECHTHOEK, {0: ((10.0, 100.0), (50.0, 140.0))}, 0, AANTAL - 1)
    with Videobron(video) as bron:
        gevolgd = volg_masker(bron, masker, 0, lambda *_: True)
    assert gevolgd is not None
    (x1, _), _ = gevolgd.punten_op(STAP)
    # Op frame 5 staat de vlek op x=60. De effen vlek is voor de tracker moeilijk (geen structuur,
    # 10 px per frame); het masker moet in elk geval duidelijk meeschuiven.
    assert x1 > 30
    assert len(gevolgd.sleutels) > 2


def test_volgen_annuleren_geeft_niets_terug(video: Path) -> None:
    masker = Masker(Vorm.RECHTHOEK, {0: ((10.0, 100.0), (50.0, 140.0))}, 0, AANTAL - 1)
    with Videobron(video) as bron:
        assert volg_masker(bron, masker, 0, lambda gedaan, _: gedaan < 3) is None
