"""Blur: alleen het gekozen gebied verandert, het origineel blijft ongemoeid."""

import numpy as np

from cloaky.kern.blur import Blurkeuze, Modus, blur_frame, hoofdbox
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def test_persoon_wordt_gepixeld_en_rest_blijft() -> None:
    beeld = np.random.default_rng(1).integers(0, 255, (200, 300, 3), dtype=np.uint8)
    persoon = Persoon(Box(100, 50, 160, 150), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0)
    geblurd = blur_frame(beeld, {1: persoon}, Blurkeuze())
    assert not np.array_equal(geblurd[60:140, 110:150], beeld[60:140, 110:150])
    # Buiten de box (met marge) is niets veranderd; het ingevoerde beeld ook niet
    assert np.array_equal(geblurd[:, :70], beeld[:, :70])
    assert np.array_equal(blur_frame(beeld, {}, Blurkeuze()), beeld)


def test_hoofdbox_volgt_hoofdpunten_en_valt_terug_op_bovenkant() -> None:
    punten = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    punten[0:5] = [[100, 60, 1], [95, 55, 1], [105, 55, 1], [88, 58, 1], [112, 58, 1]]
    met = hoofdbox(Persoon(Box(60, 30, 140, 230), punten, 1.0))
    assert met.x1 < 100 < met.x2
    assert met.y1 < 58 < met.y2
    # Zonder zichtbare hoofdpunten (rug naar de camera): hoofd aan de bovenkant van de box
    zonder = hoofdbox(Persoon(Box(60, 30, 140, 230), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0))
    assert zonder.midden[0] == 100
    assert zonder.y1 < 30 + 0.12 * 200 < zonder.y2 + 30


def _beeld_en_persoon() -> tuple[np.ndarray, Persoon]:
    beeld = np.random.default_rng(2).integers(0, 255, (200, 300, 3), dtype=np.uint8)
    return beeld, Persoon(Box(100, 50, 160, 150), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0)


def test_afwijkende_modus_per_persoon_en_niet_blurren() -> None:
    beeld, persoon = _beeld_en_persoon()
    keuze = Blurkeuze(Modus.PERSOON, {1: Modus.GEEN})
    # Persoon 1 staat op "niet blurren"; persoon 2 volgt de standaard
    uit = blur_frame(beeld, {1: persoon}, keuze)
    assert np.array_equal(uit, beeld)
    assert not np.array_equal(blur_frame(beeld, {2: persoon}, keuze), beeld)


def test_achtergrond_blurt_alles_behalve_vrijgestelde_personen() -> None:
    beeld, persoon = _beeld_en_persoon()
    keuze = Blurkeuze(Modus.PERSOON, {1: Modus.GEEN}, achtergrond=True)
    uit = blur_frame(beeld, {1: persoon, 2: persoon.verschuif(-80, 0)}, keuze)
    # Buiten de personen is alles geblurd, persoon 1 blijft scherp, persoon 2 blijft geblurd
    assert not np.array_equal(uit[:, 250:], beeld[:, 250:])
    assert np.array_equal(uit[60:140, 110:150], beeld[60:140, 110:150])
    assert not np.array_equal(uit[60:140, 30:70], beeld[60:140, 30:70])


def test_blur_wint_van_vrijstelling_bij_overlap_in_elke_volgorde() -> None:
    beeld, persoon = _beeld_en_persoon()
    keuze = Blurkeuze(Modus.PERSOON, {1: Modus.GEEN}, achtergrond=True)
    # Persoon 2 staat deels over persoon 1 heen; de uitkomst hangt niet van de volgorde af
    een, twee = persoon, persoon.verschuif(30, 0)
    voor = blur_frame(beeld, {1: een, 2: twee}, keuze)
    achter = blur_frame(beeld, {2: twee, 1: een}, keuze)
    assert np.array_equal(voor, achter)
    # Het stuk van persoon 2 dat over persoon 1 valt is geblurd
    assert not np.array_equal(voor[60:140, 150:170], beeld[60:140, 150:170])
