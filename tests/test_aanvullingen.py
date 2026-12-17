"""Gebeurtenissen, controle, uiterlijk en blurkracht."""

from dataclasses import replace
from pathlib import Path

import numpy as np

from cloaky.kern.analyse import Analyse, analyseer, voeg_samen
from cloaky.kern.batch import uitvoerpad, verwerk
from cloaky.kern.blur import Blurkeuze, Modus, Sterkte, blur_frame
from cloaky.kern.controle import Reden, controleer
from cloaky.kern.gebeurtenis import gebeurtenissen, volgende, vorige
from cloaky.kern.masker import Masker, Vorm
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort
from cloaky.kern.uiterlijk import afstand, handtekening
from tests.test_analyse import DETECTOR

PLAAT = Soort.KENTEKEN.value  # eerste kenteken-id


def _persoon(zekerheid: float = 0.9) -> Persoon:
    return Persoon(Box(10, 10, 40, 90), np.zeros((AANTAL_PUNTEN, 3), np.float32), zekerheid)


def test_gebeurtenissen_en_springen() -> None:
    analyse = Analyse({f: {1: _persoon()} for f in range(10, 15)}, "-")
    masker = Masker(Vorm.RECHTHOEK, {0: ((0.0, 0.0), (5.0, 5.0))}, 30, 40)
    frames = gebeurtenissen(analyse, [masker])
    assert frames == [10, 14, 30, 40]
    assert volgende(frames, 10) == 14 and volgende(frames, 40) is None
    assert vorige(frames, 30) == 14 and vorige(frames, 10) is None


def test_controle_vindt_korte_en_onzekere_sporen() -> None:
    per_frame = {f: {1: _persoon(0.9)} for f in range(20)}
    for f in range(20):
        per_frame[f][2] = _persoon(0.3)
    per_frame[3][3] = _persoon(0.9)
    twijfels = controleer(Analyse(per_frame, "-"), 10, Blurkeuze())
    assert {(t.persoon_id, t.reden) for t in twijfels} == {(2, Reden.ONZEKER), (3, Reden.KORT)}


def test_controle_waarschuwt_voor_wie_niet_geblurd_wordt() -> None:
    analyse = Analyse({f: {1: _persoon(0.9), 2: _persoon(0.9)} for f in range(20)}, "-")
    # Standaard op niet blurren: iedereen blijft herkenbaar, behalve wie een eigen keuze heeft
    keuze = Blurkeuze(standaard=Modus.GEEN, afwijkend={2: Modus.PERSOON})
    assert [(t.persoon_id, t.reden) for t in controleer(analyse, 10, keuze)] == [
        (1, Reden.ONGEBLURD)
    ]
    # Een bewuste wissel (deels scherp) is geen vergissing
    assert controleer(analyse, 10, replace(keuze, wissels={1: frozenset({5})})) == []
    # Een lege wissel (aan- en weer uitgezet op hetzelfde frame) is geen bewuste keuze
    assert controleer(analyse, 10, replace(keuze, wissels={1: frozenset()}))


def test_samenvoegen_vervangt_het_stuk_en_laat_ids_niet_botsen() -> None:
    oud = Analyse({0: {1: _persoon()}, 5: {1: _persoon(), PLAAT: _persoon()}}, "a")
    nieuw = Analyse({5: {1: _persoon(), PLAAT: _persoon()}, 6: {1: _persoon()}}, "b")
    samen = voeg_samen(oud, nieuw, (5, 6))
    assert set(samen.per_frame[0]) == {1}
    # Het stuk is vervangen: de nieuwe persoon en het nieuwe kenteken krijgen eigen ids
    assert set(samen.per_frame[5]) == {2, PLAAT + 1}


def test_kledingkleur_verschilt_per_persoon() -> None:
    rood = np.zeros((100, 60, 3), np.uint8)
    rood[:] = (0, 0, 255)
    blauw = np.zeros((100, 60, 3), np.uint8)
    blauw[:] = (255, 0, 0)
    box = Box(5, 5, 55, 95)
    a, b = handtekening(rood, box, 1.0), handtekening(blauw, box, 1.0)
    assert a is not None and b is not None
    assert afstand(a, a) < 0.01 < 0.9 < afstand(a, b)
    assert handtekening(rood, Box(0, 0, 5, 5), 1.0) is None


def test_zwart_afdekken_en_fijnere_blur() -> None:
    beeld = np.random.default_rng(2).integers(1, 255, (120, 160, 3), dtype=np.uint8)
    personen = {1: Persoon(Box(40, 20, 100, 100), np.zeros((AANTAL_PUNTEN, 3), np.float32), 1.0)}
    zwart = blur_frame(beeld, personen, Blurkeuze(sterkte=Sterkte.ZWART))
    assert zwart[60, 70].sum() == 0
    fijn = blur_frame(beeld, personen, Blurkeuze(sterkte=Sterkte.FIJN))
    sterk = blur_frame(beeld, personen, Blurkeuze(sterkte=Sterkte.STERK))
    # Sterker = grover = minder verschillende kleuren in het gebied
    assert len(np.unique(sterk[25:95, 45:95].reshape(-1, 3), axis=0)) < len(
        np.unique(fijn[25:95, 45:95].reshape(-1, 3), axis=0)
    )


def test_rapport_noemt_personen_kentekens_en_maskers() -> None:
    from datetime import datetime

    from cloaky.kern.rapport import maak_rapport

    analyse = Analyse({0: {1: _persoon(), PLAAT: _persoon()}, 25: {1: _persoon()}}, "CPU")
    masker = Masker(Vorm.ELLIPS, {0: ((0.0, 0.0), (5.0, 5.0))}, 0, 50, True, "hek")
    tekst = maak_rapport(
        "a.mp4", "a_geblurd.mp4", datetime(2026, 12, 10, 20, 0), analyse,
        Blurkeuze(wissels={1: frozenset({10})}), {1: "Jan"}, [masker], 25.0,
    )  # fmt: skip
    assert "- Jan: 0:00:00.0 - 0:00:01.0, hele persoon; blur wisselt op 0:00:00.4" in tekst
    assert "- Kenteken 1:" in tekst and "- hek: ellips" in tekst


def test_batch_exporteert_met_rapport_en_slaat_bestaande_over(video: Path) -> None:
    meldingen: list[tuple[int, int]] = []

    def voortgang(gedaan: int, totaal: int) -> bool:
        meldingen.append((gedaan, totaal))
        return True

    klaar = verwerk([video], DETECTOR, [], frozenset(Soort), Blurkeuze(), voortgang)
    assert klaar == [uitvoerpad(video)] and klaar[0].exists()
    assert klaar[0].with_suffix(".txt").exists()
    # Eindstand: alles klaar; een tweede keer is er niets meer te doen
    assert meldingen[-1][0] == meldingen[-1][1]
    assert verwerk([video], DETECTOR, [], frozenset(Soort), Blurkeuze(), lambda *_: True) == []


def test_analyse_van_een_stuk_beperkt_zich_tot_dat_stuk(video: Path) -> None:
    analyse = analyseer(video, DETECTOR, 1, lambda *_: True, bereik=(5, 9))
    assert analyse is not None
    assert min(analyse.per_frame) >= 5 - 10 and 5 in analyse.per_frame


def test_voeg_samen_schuift_ids_per_soort() -> None:
    fiets = Soort.FIETS.id_van(1)
    oud = Analyse({0: {1: _persoon(), fiets: _persoon()}}, "a")
    nieuw = Analyse({9: {1: _persoon(), fiets: _persoon()}}, "b")
    samen = voeg_samen(oud, nieuw, (5, 20))
    assert set(samen.per_frame[9]) == {2, Soort.FIETS.id_van(2)}
