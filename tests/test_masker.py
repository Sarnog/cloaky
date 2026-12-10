"""Masker: vorm tussen sleutelframes en bereik."""

from cloaky.kern.masker import Masker, Vorm


def test_punten_worden_tussen_sleutelframes_geinterpoleerd() -> None:
    masker = Masker(Vorm.RECHTHOEK, {0: ((0, 0), (10, 10)), 10: ((100, 0), (110, 10))}, 0, 20)
    assert masker.punten_op(5) == ((50, 0), (60, 10))
    # Voor het eerste en na het laatste sleutelframe blijft de vorm staan
    assert masker.punten_op(10) == masker.punten_op(15) == ((100, 0), (110, 10))
    assert masker.actief(20) and not masker.actief(21)


def test_veelhoek_met_ander_aantal_punten_blijft_staan_en_sleutel_vervangen() -> None:
    drie = ((0, 0), (10, 0), (0, 10))
    vier = ((0, 0), (10, 0), (10, 10), (0, 10))
    masker = Masker(Vorm.VEELHOEK, {0: drie, 10: vier}, 0, 10)
    assert masker.punten_op(5) == drie
    nieuw = masker.met_sleutel(10, drie)
    assert nieuw.punten_op(10) == drie and masker.punten_op(10) == vier
