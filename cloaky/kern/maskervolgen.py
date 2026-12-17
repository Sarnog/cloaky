"""Een handmatig masker automatisch laten meebewegen met wat eronder zit (objecttracking)."""

from dataclasses import replace

from cloaky.kern.analyse import Voortgang
from cloaky.kern.bron import Bron
from cloaky.kern.masker import Masker, Punt
from cloaky.kern.objectvolger import ObjectVolger

# Elke zoveel frames komt er een sleutelframe bij; ertussen schuift het masker rechtlijnig mee
STAP = 5


def volg_masker(bron: Bron, masker: Masker, begin: int, voortgang: Voortgang) -> Masker | None:
    """Volgt de inhoud van het masker vanaf frame `begin` tot het einde van het masker.

    Sleutelframes na `begin` worden vervangen door de gevolgde posities; raakt de volger het
    object kwijt, dan stopt het volgen en blijft de laatste stand staan. None bij annuleren.
    """
    start = masker.punten_op(begin)
    omlijning = _omlijning(start)
    x1, y1, x2, y2 = omlijning
    sleutels = {f: p for f, p in masker.sleutels.items() if f <= begin}
    sleutels[begin] = start
    volger = ObjectVolger()
    totaal = max(masker.tot - begin + 1, 1)
    laatste, laatste_vak = begin, (x1, y1, x2 - x1, y2 - y1)
    # Decoderen op een eigen thread, naast het volgen op het gekozen rekenapparaat
    with bron.vooruit(begin) as frames:
        for nummer, beeld in frames:
            if nummer > masker.tot:
                break
            if nummer == begin:
                volger.start(beeld, laatste_vak)
            elif (vak := volger.volg(beeld)) is None:
                break
            else:
                laatste, laatste_vak = nummer, vak
                if (nummer - begin) % STAP == 0:
                    sleutels[nummer] = _verschuif(start, omlijning, vak)
            if not voortgang(nummer - begin + 1, totaal):
                return None
    # Het laatst gevolgde frame krijgt altijd een sleutel, ook als het geen veelvoud van STAP is
    if laatste > begin and laatste not in sleutels:
        sleutels[laatste] = _verschuif(start, omlijning, laatste_vak)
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
