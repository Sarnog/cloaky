"""Tracker: dezelfde persoon houdt hetzelfde id, ook als de detectie even ontbreekt."""

import numpy as np

from cloaky.kern.tracker import MAX_GEMIST, Tracker
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon


def persoon(x: float) -> Persoon:
    return Persoon(Box(x, 100, x + 50, 200), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0)


def test_zelfde_persoon_houdt_id_en_nieuwe_krijgt_ander_id() -> None:
    tracker = Tracker()
    assert set(tracker.bijwerken(0, [persoon(0)])) == {1}
    assert set(tracker.bijwerken(1, [persoon(5)])) == {1}
    # Een tweede persoon ver weg is een nieuw spoor
    assert set(tracker.bijwerken(2, [persoon(10), persoon(400)])) == {1, 2}


def test_voorspelt_beweging_tussen_detecties() -> None:
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0)])
    tracker.bijwerken(2, [persoon(20)])
    # Gemeten 10 px per frame, gladgestreken tot 5: frame 4 ligt 2 frames voorbij x = 20
    assert tracker.voorspel(4)[1].box.x1 == 30


def test_spoor_vervalt_na_te_vaak_missen() -> None:
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0)])
    for frame in range(1, MAX_GEMIST + 2):
        uitkomst = tracker.bijwerken(frame, [])
    assert uitkomst == {}
