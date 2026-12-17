"""Blur: alleen het gekozen gebied verandert, het origineel blijft ongemoeid."""

import numpy as np

from cloaky.kern.blur import Blurkeuze, Modus, blur_frame, hoofdbox
from cloaky.kern.masker import Masker, Vorm
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort

PLAAT = Soort.KENTEKEN.value  # eerste kenteken-id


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


def test_masker_blurt_alleen_binnen_zijn_vorm_en_actieve_frames() -> None:
    beeld, _ = _beeld_en_persoon()
    masker = Masker(Vorm.RECHTHOEK, {10: ((20, 20), (80, 80))}, van=10, tot=20)
    keuze = Blurkeuze(maskers=[masker])
    binnen = blur_frame(beeld, {}, keuze, nummer=15)
    assert not np.array_equal(binnen[30:70, 30:70], beeld[30:70, 30:70])
    assert np.array_equal(binnen[:, 100:], beeld[:, 100:])
    # Buiten het bereik van het masker verandert er niets
    assert np.array_equal(blur_frame(beeld, {}, keuze, nummer=21), beeld)


def test_veelhoekmasker_en_vrijgesteld_masker_bij_omkeren() -> None:
    beeld, _ = _beeld_en_persoon()
    driehoek = Masker(Vorm.VEELHOEK, {0: ((20, 20), (100, 20), (20, 100))}, van=0, tot=5)
    uit = blur_frame(beeld, {}, Blurkeuze(maskers=[driehoek]), nummer=0)
    # Binnen de driehoek geblurd, de hoek rechtsonder (buiten de vorm) niet
    assert not np.array_equal(uit[25:45, 25:45], beeld[25:45, 25:45])
    assert np.array_equal(uit[90:100, 90:100], beeld[90:100, 90:100])
    vrij = Masker(Vorm.RECHTHOEK, {0: ((150, 50), (250, 150))}, van=0, tot=5, blurren=False)
    omgekeerd = blur_frame(beeld, {}, Blurkeuze(achtergrond=True, maskers=[vrij]), nummer=0)
    assert np.array_equal(omgekeerd[60:140, 160:240], beeld[60:140, 160:240])
    assert not np.array_equal(omgekeerd[:, :100], beeld[:, :100])


def test_blur_van_een_persoon_kan_in_een_stuk_van_het_spoor_uit() -> None:
    beeld, persoon = _beeld_en_persoon()
    # Uit vanaf frame 10, weer aan vanaf frame 20
    keuze = Blurkeuze(wissels={1: frozenset({10, 20})})
    assert [keuze.modus(1, f) for f in (5, 10, 15, 20, 25)] == [
        Modus.PERSOON,
        Modus.GEEN,
        Modus.GEEN,
        Modus.PERSOON,
        Modus.PERSOON,
    ]
    assert np.array_equal(blur_frame(beeld, {1: persoon}, keuze, nummer=15), beeld)
    assert not np.array_equal(blur_frame(beeld, {1: persoon}, keuze, nummer=25), beeld)


def test_kenteken_wordt_nooit_als_gezicht_geblurd() -> None:
    keuze = Blurkeuze(standaard=Modus.GEZICHT)
    assert keuze.modus(PLAAT, 0) is Modus.PERSOON
    assert keuze.modus(1, 0) is Modus.GEZICHT
    # De standaard geldt voor personen; een andere soort volgt zijn eigen vinkje
    assert Blurkeuze(standaard=Modus.GEEN).modus(PLAAT, 0) is Modus.PERSOON
    uit = Blurkeuze(soorten={Soort.KENTEKEN: False, Soort.FIETS: True})
    assert uit.modus(PLAAT, 0) is Modus.GEEN
    assert uit.modus(Soort.FIETS.id_van(1), 0) is Modus.PERSOON
    assert uit.modus(1, 0) is Modus.PERSOON
    # Een eigen keuze per object wint van het vinkje van de soort
    assert Blurkeuze(afwijkend={PLAAT: Modus.GEEN}).modus(PLAAT, 0) is Modus.GEEN


def test_zonder_blur_komt_het_beeld_zelf_terug() -> None:
    # Geen kopie van een heel frame als er niets te blurren valt
    beeld = np.zeros((20, 20, 3), np.uint8)
    assert blur_frame(beeld, {}, Blurkeuze()) is beeld
