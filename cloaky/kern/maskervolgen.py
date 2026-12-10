"""Een handmatig masker automatisch laten meebewegen met wat eronder zit (objecttracking)."""

from dataclasses import replace

import cv2

from cloaky.kern.analyse import Voortgang
from cloaky.kern.bron import Bron
from cloaky.kern.masker import Masker, Punt

# Elke zoveel frames komt er een sleutelframe bij; ertussen schuift het masker rechtlijnig mee
STAP = 5


def volg_masker(bron: Bron, masker: Masker, begin: int, voortgang: Voortgang) -> Masker | None:
    """Volgt de inhoud van het masker vanaf frame `begin` tot het einde van het masker.

    Sleutelframes na `begin` worden vervangen door de gevolgde posities; raakt de tracker het
    object kwijt, dan stopt het volgen en blijft de laatste stand staan. None bij annuleren.
    """
    start = masker.punten_op(begin)
    x1, y1, x2, y2 = _omlijning(start)
    sleutels = {f: p for f, p in masker.sleutels.items() if f <= begin}
    sleutels[begin] = start
    tracker = cv2.TrackerMIL.create()
    totaal = max(masker.tot - begin + 1, 1)
    laatste: int = begin
    laatste_vak: tuple[float, float, float, float] = (x1, y1, x2 - x1, y2 - y1)
    for nummer, beeld in bron.frames(begin):
        if nummer > masker.tot:
            break
        if nummer == begin:
            # De tracker wil een rechthoek (x, y, breedte, hoogte) binnen het beeld
            hoogte, breedte = beeld.shape[:2]
            begin_vak = (
                max(round(x1), 0),
                max(round(y1), 0),
                min(max(round(x2 - x1), 4), breedte - max(round(x1), 0)),
                min(max(round(y2 - y1), 4), hoogte - max(round(y1), 0)),
            )
            tracker.init(beeld, begin_vak)
        else:
            gevonden, vak = tracker.update(beeld)
            if not gevonden:
                break
            laatste, laatste_vak = nummer, (vak[0], vak[1], vak[2], vak[3])
            if (nummer - begin) % STAP == 0:
                sleutels[nummer] = _verschuif(start, (x1, y1, x2, y2), laatste_vak)
        if not voortgang(nummer - begin + 1, totaal):
            return None
    # Het laatst gevolgde frame krijgt altijd een sleutel, ook als het geen veelvoud van STAP is
    if laatste > begin and laatste not in sleutels:
        sleutels[laatste] = _verschuif(start, (x1, y1, x2, y2), laatste_vak)
    return replace(masker, sleutels=sleutels)


def _omlijning(punten: tuple[Punt, ...]) -> tuple[float, float, float, float]:
    xs, ys = [p[0] for p in punten], [p[1] for p in punten]
    return min(xs), min(ys), max(xs), max(ys)


def _verschuif(
    punten: tuple[Punt, ...],
    oud: tuple[float, float, float, float],
    vak: tuple[float, float, float, float],
) -> tuple[Punt, ...]:
    """Zet de punten over van de oude omlijning naar de nieuwe (x, y, breedte, hoogte)."""
    x1, y1, x2, y2 = oud
    nx, ny, nb, nh = vak
    sx, sy = nb / max(x2 - x1, 1), nh / max(y2 - y1, 1)
    return tuple((nx + (x - x1) * sx, ny + (y - y1) * sy) for x, y in punten)
