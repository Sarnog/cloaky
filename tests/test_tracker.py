"""Tracker: dezelfde persoon houdt hetzelfde id, ook als de detectie even ontbreekt of twijfelt."""

import numpy as np

from cloaky.kern.tracker import HOOG, MAX_GEMIST, Tracker, interpoleer, verbind
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort

PLAAT = Soort.KENTEKEN.value  # eerste kenteken-id


def persoon(x: float, zekerheid: float = 0.9, hoogte: float = 100) -> Persoon:
    punten = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    return Persoon(Box(x, 100, x + hoogte / 3, 100 + hoogte), punten, zekerheid)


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


def test_snelle_kleine_persoon_blijft_dezelfde() -> None:
    # Beweegt meer dan zijn eigen breedte per ronde: zonder overlap, maar wel dichtbij
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0)])
    assert set(tracker.bijwerken(3, [persoon(45)])) == {1}


def test_onzekere_detectie_houdt_bestaand_spoor_vast_maar_start_geen_nieuw() -> None:
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0)])
    twijfel = persoon(5, zekerheid=HOOG - 0.1)
    assert set(tracker.bijwerken(1, [twijfel])) == {1}
    assert tracker.bijwerken(2, [persoon(500, zekerheid=HOOG - 0.1)]).keys() == {1}


def test_spoor_vervalt_na_te_vaak_missen() -> None:
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0)])
    for frame in range(1, MAX_GEMIST + 2):
        uitkomst = tracker.bijwerken(frame, [])
    assert uitkomst == {}


def test_bevestigd_alleen_bij_herhaling_of_hoge_zekerheid() -> None:
    tracker = Tracker()
    tracker.bijwerken(0, [persoon(0, HOOG + 0.05), persoon(500, 0.9)])
    # Persoon 1 is één keer matig gezien (ruis), persoon 2 één keer heel zeker
    assert tracker.bevestigd() == {2}
    tracker.bijwerken(1, [persoon(2, HOOG + 0.05)])
    assert tracker.bevestigd() == {1, 2}


def test_verbind_plakt_sporen_en_interpoleert_het_gat() -> None:
    per_frame = {0: {1: persoon(0)}, 1: {1: persoon(10)}, 6: {2: persoon(60)}, 7: {2: persoon(70)}}
    verbonden = verbind(per_frame, max_gat=10, fps=10)
    # Het tweede spoor krijgt het id van het eerste en het gat is gevuld
    assert all(set(personen) == {1} for personen in verbonden.values())
    assert sorted(verbonden) == list(range(8))
    assert verbonden[3][1].box.x1 == 30


def test_verbind_laat_verre_of_late_sporen_los() -> None:
    per_frame = {0: {1: persoon(0)}, 5: {2: persoon(900)}, 50: {3: persoon(5)}}
    verbonden = verbind(per_frame, max_gat=10, fps=10)
    assert [set(verbonden[f]) for f in (0, 5, 50)] == [{1}, {2}, {3}]


def test_interpoleer_maakt_sprong_tussen_detecties_vloeiend() -> None:
    # Voorspeld (verkeerd) op frame 1 en 2; echte detecties op 0 en 3
    per_frame = {0: {1: persoon(0)}, 1: {1: persoon(50)}, 2: {1: persoon(60)}, 3: {1: persoon(30)}}
    glad = interpoleer(per_frame, {1: {0, 3}})
    assert [glad[f][1].box.x1 for f in range(4)] == [0, 10, 20, 30]


def test_verbind_gebruikt_snelheid_voor_snelle_persoon() -> None:
    # Loopt 20 px per frame; 5 frames later is hij ver weg van waar hij verdween, maar op koers
    per_frame = {f: {1: persoon(20 * f)} for f in range(5)} | {10: {2: persoon(20 * 10)}}
    verbonden = verbind(per_frame, max_gat=10, fps=10)
    assert all(set(personen) == {1} for personen in verbonden.values())


def test_verbind_plakt_nooit_een_kenteken_aan_een_persoon() -> None:
    per_frame = {0: {1: persoon(0)}, 1: {1: persoon(10)}, 6: {PLAAT: persoon(60)}}
    verbonden = verbind(per_frame, max_gat=10, fps=10)
    assert set(verbonden[6]) == {PLAAT} and sorted(verbonden) == [0, 1, 6]


def _kleur(*waarden: float) -> np.ndarray:
    kleur = np.zeros(8, np.float32)
    kleur[: len(waarden)] = waarden
    return kleur / kleur.sum()


def test_verbind_wijst_andere_kleding_af_en_herkent_terugkomer() -> None:
    # Spoor 1 eindigt; 2 (andere kleding) begint ernaast; 3 (zelfde kleding) komt 50 frames later
    per_frame = {
        0: {1: persoon(0)},
        5: {2: persoon(10)},
        60: {3: persoon(900)},
    }
    uiterlijk = {1: _kleur(1, 0), 2: _kleur(0, 1), 3: _kleur(1, 0.01)}
    verbonden = verbind(per_frame, max_gat=10, fps=10, uiterlijk=uiterlijk, herken_gat=100)
    # 2 blijft een eigen persoon (kleding wijkt af); 3 krijgt het id van 1 zonder gat te vullen
    assert set(verbonden[5]) == {2} and set(verbonden[60]) == {1}
    assert sorted(verbonden) == [0, 5, 60]


def test_lichaam_met_veel_punten_start_ook_bij_lagere_zekerheid() -> None:
    def met_punten(aantal: int, zekerheid: float) -> Persoon:
        basis = persoon(0, zekerheid)
        punten = basis.punten.copy()
        punten[:aantal, 2] = 0.9
        return Persoon(basis.box, punten, zekerheid)

    # Bovenlijf met 11 zichtbare punten en zekerheid 0,35: een echt lichaam
    assert set(Tracker().bijwerken(0, [met_punten(11, 0.35)])) == {1}
    # Een lamp (8 punten) of een te lage zekerheid start niets
    assert Tracker().bijwerken(0, [met_punten(8, 0.35)]) == {}
    assert Tracker().bijwerken(0, [met_punten(11, 0.25)]) == {}
