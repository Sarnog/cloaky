"""Tests voor de gedeelde dataclasses in kern/typen.py."""

from cloaky.kern.typen import Box


def test_vergroot_voegt_marge_rondom_toe() -> None:
    # 15% van 100 breed en 200 hoog = 15 en 30 pixels aan elke kant
    assert Box(100, 100, 200, 300).vergroot(0.15) == Box(85, 70, 215, 330)


def test_begrens_knipt_af_op_frame() -> None:
    assert Box(-10, -5, 1930, 1100).begrens(1920, 1080) == Box(0, 0, 1920, 1080)


def test_begrens_box_buiten_beeld_heeft_geen_negatieve_afmetingen() -> None:
    # Volledig rechts van het frame: wordt een lege box op de rand
    box = Box(2000, 100, 2100, 200).begrens(1920, 1080)
    assert (box.breedte, box.hoogte) == (0, 100)


def test_afmetingen() -> None:
    box = Box(10, 20, 50, 100)
    assert (box.breedte, box.hoogte) == (40, 80)


def test_soorten_hebben_eigen_id_reeks_en_naam() -> None:
    from cloaky.kern.typen import Soort, soort_van, standaardnaam, volgnummer

    fiets = Soort.FIETS.id_van(3)
    assert soort_van(fiets) is Soort.FIETS and volgnummer(fiets) == 3
    assert soort_van(7) is Soort.PERSOON and volgnummer(7) == 7
    assert standaardnaam(fiets) == "Fiets 3" and standaardnaam(7) == "Persoon 7"
