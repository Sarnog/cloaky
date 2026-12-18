"""Volgt personen over frames heen: koppelen op afstand en grootte, met snelheidsvoorspelling.

Werkt in twee stappen (zoals ByteTrack): zekere detecties koppelen eerst en mogen een nieuwe
persoon starten; onzekere detecties dienen alleen om een bestaande persoon vast te houden, bv. als
die achter een auto langs loopt en het model even twijfelt.
"""

from collections.abc import Mapping
from dataclasses import astuple, dataclass
from itertools import pairwise
from math import hypot

import numpy as np

from cloaky.kern.typen import Box, PersonenPerFrame, Persoon, bereiken, soort_van
from cloaky.kern.uiterlijk import afstand

# Vanaf deze zekerheid mag een detectie een nieuwe persoon starten
HOOG = 0.45
# Een detectie met zoveel goed zichtbare lichaamspunten (een echt lichaam: lampen halen er hooguit
# 8) mag al vanaf deze lagere zekerheid een nieuwe persoon starten. Bovenlijven en mensen achter
# een raam of dicht bij een ander haalden HOOG niet en bleven ongeblurd (gemeten op echte opnames)
VEEL_PUNTEN = 10
HOOG_MET_VEEL_PUNTEN = 0.30
# Een detectie hoort bij een persoon als hun middens minder dan dit uit elkaar liggen, als
# aandeel van de grootste afmeting van de twee, en de afmetingen niet te veel verschillen
MAX_AFSTAND = 0.6
MAX_VERSCHIL = 2.0
# Zoveel detectierondes mag een persoon gemist worden voor het spoor vervalt
MAX_GEMIST = 4
# Aandeel van de nieuwe snelheid in de gemiddelde snelheid (rest is de vorige schatting)
GLADDING = 0.5
# Een persoon telt pas echt mee als hij zo vaak gedetecteerd is, of één keer heel zeker
MIN_TREFFERS = 2
ZEKER = 0.6
# Een persoon die zo lang uit beeld of niet gedetecteerd was, kan dezelfde zijn; per seconde gat
# mag de plek zoveel afmetingen verder liggen (bovenop MAX_AFSTAND)
EXTRA_AFSTAND_PER_S = 0.8
# Twee sporen met een kleurverschil boven dit zijn niet dezelfde persoon, ook niet op dezelfde plek
MAX_KLEURVERSCHIL = 0.5
# Wie na een lang gat terugkomt is alleen dezelfde bij een kleurverschil onder dit; die koppelingen
# komen na alle koppelingen op plek en snelheid
HERKEN_DREMPEL = 0.2
HERKEN_PRIJS = 100.0
# Over zoveel frames wordt de snelheid van een persoon bij het begin of einde van zijn spoor bepaald
SNELHEID_FRAMES = 8


@dataclass(slots=True)
class _Spoor:
    persoon: Persoon
    laatst: int
    # Verplaatsing van het midden in pixels per frame
    snelheid: tuple[float, float] = (0.0, 0.0)
    gemist: int = 0

    def voorspel(self, frame: int) -> Persoon:
        n = frame - self.laatst
        return self.persoon.verschuif(self.snelheid[0] * n, self.snelheid[1] * n)


class Tracker:
    def __init__(self) -> None:
        self._sporen: dict[int, _Spoor] = {}
        self._volgend = 1
        # Per persoon: aantal detecties en de hoogste zekerheid, ook van vervallen sporen
        self._treffers: dict[int, int] = {}
        self._beste: dict[int, float] = {}
        # Personen die in de laatste `bijwerken` echt gedetecteerd zijn (de rest is voorspeld)
        self.gemeten: set[int] = set()

    def bevestigd(self) -> set[int]:
        """Personen die vaak genoeg of zeker genoeg gedetecteerd zijn om echt te zijn."""
        return {
            i for i, n in self._treffers.items() if n >= MIN_TREFFERS or self._beste[i] >= ZEKER
        }

    def voorspel(self, frame: int) -> dict[int, Persoon]:
        """Frame zonder detectie: elke persoon schuift door met zijn laatst bekende snelheid."""
        return {i: s.voorspel(frame) for i, s in self._sporen.items()}

    def bijwerken(self, frame: int, detecties: list[Persoon]) -> dict[int, Persoon]:
        """Koppelt detecties aan bestaande sporen en maakt voor de rest nieuwe aan."""
        voorspeld = self.voorspel(frame)
        zeker = [d for d in detecties if _mag_starten(d)]
        gekoppeld = _koppel(voorspeld, zeker)
        # Wie nog geen detectie heeft, krijgt een tweede kans met de onzekere detecties
        over = {i: p for i, p in voorspeld.items() if i not in gekoppeld}
        gekoppeld |= _koppel(over, [d for d in detecties if not _mag_starten(d)])
        self.gemeten = set(gekoppeld)
        for i, detectie in gekoppeld.items():
            self._verwerk(self._sporen[i], frame, detectie)
            self._tel(i, detectie)
        gebruikt = {id(d) for d in gekoppeld.values()}
        for detectie in zeker:
            if id(detectie) not in gebruikt:
                self._sporen[self._volgend] = _Spoor(detectie, frame)
                self.gemeten.add(self._volgend)
                self._tel(self._volgend, detectie)
                self._volgend += 1
        for i in [i for i in voorspeld if i not in gekoppeld]:
            self._sporen[i].gemist += 1
            if self._sporen[i].gemist > MAX_GEMIST:
                del self._sporen[i]
        return {i: s.voorspel(frame) for i, s in self._sporen.items()}

    def _tel(self, persoon_id: int, detectie: Persoon) -> None:
        self._treffers[persoon_id] = self._treffers.get(persoon_id, 0) + 1
        self._beste[persoon_id] = max(self._beste.get(persoon_id, 0.0), detectie.zekerheid)

    @staticmethod
    def _verwerk(spoor: _Spoor, frame: int, detectie: Persoon) -> None:
        """Werkt een spoor bij met een nieuwe detectie en schat de snelheid opnieuw."""
        n = frame - spoor.laatst
        (x0, y0), (x1, y1) = spoor.persoon.box.midden, detectie.box.midden
        vx, vy = spoor.snelheid
        spoor.snelheid = (
            vx + GLADDING * ((x1 - x0) / n - vx),
            vy + GLADDING * ((y1 - y0) / n - vy),
        )
        spoor.persoon, spoor.laatst, spoor.gemist = detectie, frame, 0


def _mag_starten(detectie: Persoon) -> bool:
    """Zeker genoeg om een nieuwe persoon te beginnen (en om voorrang te krijgen bij koppelen)."""
    return detectie.zekerheid >= HOOG or (
        detectie.zekerheid >= HOOG_MET_VEEL_PUNTEN and detectie.zichtbare_punten >= VEEL_PUNTEN
    )


def _afstand(a: Box, b: Box) -> float | None:
    """Genormeerde afstand tussen twee boxen, of None als ze niet bij elkaar kunnen horen."""
    groot, klein = max(a.maat, b.maat), min(a.maat, b.maat)
    if klein <= 0 or groot / klein > MAX_VERSCHIL:
        return None
    (xa, ya), (xb, yb) = a.midden, b.midden
    afstand = hypot(xa - xb, ya - yb) / groot
    return afstand if afstand <= MAX_AFSTAND else None


def _koppel(voorspeld: dict[int, Persoon], detecties: list[Persoon]) -> dict[int, Persoon]:
    """Koppelt per spoor de best passende detectie; elke detectie hoort bij hooguit één spoor."""
    paren = []
    for i, persoon in voorspeld.items():
        for k, detectie in enumerate(detecties):
            if (afstand := _afstand(persoon.box, detectie.box)) is not None:
                # Dichtbij én overlappend is het beste; overlap weegt mee bij twee dichte buren
                paren.append((afstand - 0.5 * persoon.box.iou(detectie.box), i, k))
    gekoppeld: dict[int, Persoon] = {}
    gebruikt: set[int] = set()
    for _, i, k in sorted(paren):
        if i not in gekoppeld and k not in gebruikt:
            gekoppeld[i] = detecties[k]
            gebruikt.add(k)
    return gekoppeld


def verbind(
    per_frame: PersonenPerFrame,
    max_gat: int,
    fps: float,
    uiterlijk: Mapping[int, np.ndarray] | None = None,
    herken_gat: int = 0,
) -> PersonenPerFrame:
    """Plakt sporen aan elkaar die bij dezelfde persoon horen en vult het gat daartussen.

    Een persoon die achter een auto of boom langs liep, kreeg daardoor een nieuw id. Als een spoor
    binnen `max_gat` frames na het einde van een ander begint, op een plek die erbij past, zijn het
    dezelfde: ze delen één id en de tussenliggende frames worden geïnterpoleerd, zodat de blur
    doorloopt en één keuze in de lijst volstaat.

    Met `uiterlijk` (kleuren van de kleding per persoon) wordt een koppeling afgewezen als de
    kleding duidelijk verschilt, en komt iemand die tot `herken_gat` frames later terugkomt met
    zeer gelijkende kleding op elke plek ook bij hetzelfde id. Voor dat lange gat blijft de blur
    niet doorlopen: ze delen alleen het id.
    """
    bereik = bereiken(per_frame)
    paren = []
    for a, (_, einde) in bereik.items():
        for b, (begin, _) in bereik.items():
            prijs = _prijs(per_frame, (a, einde), (b, begin), (max_gat, herken_gat), fps, uiterlijk)
            if prijs is not None:
                paren.append((prijs, a, b))
    opvolger: dict[int, int] = {}
    voorganger: dict[int, int] = {}
    for _, a, b in sorted(paren):
        if a not in opvolger and b not in voorganger:
            opvolger[a], voorganger[b] = b, a
    verbonden: PersonenPerFrame = {f: dict(p) for f, p in per_frame.items()}
    for a, b in opvolger.items():
        laatste, eerste = bereik[a][1], bereik[b][0]
        van, naar = per_frame[laatste][a], per_frame[eerste][b]
        gat = eerste - laatste
        # Na een lang gat (iemand die terugkwam) loopt de blur niet door: er is niets te blurren
        for stap in range(1, gat if gat <= max_gat else 1):
            verbonden.setdefault(laatste + stap, {})[b] = _tussen(van, naar, stap / gat)
    # Elke keten krijgt het id van zijn eerste schakel
    for b in voorganger:
        wortel = b
        while wortel in voorganger:
            wortel = voorganger[wortel]
        for personen in verbonden.values():
            if b in personen:
                personen[wortel] = personen.pop(b)
    return verbonden


def _prijs(
    per_frame: PersonenPerFrame,
    einde: tuple[int, int],
    begin: tuple[int, int],
    gaten: tuple[int, int],
    fps: float,
    uiterlijk: Mapping[int, np.ndarray] | None,
) -> float | None:
    """Wat het kost om spoor `einde` (id, laatste frame) aan `begin` (id, eerste frame) te plakken.

    None als ze niet bij elkaar horen; lager is beter. `gaten` is (max_gat, herken_gat).
    """
    (a, laatst), (b, eerst) = einde, begin
    max_gat, herken_gat = gaten
    gat = eerst - laatst
    # Een kenteken wordt nooit aan een persoon geplakt, een fiets nooit aan een auto, enzovoort
    if a == b or not 0 < gat <= max(max_gat, herken_gat) or soort_van(a) is not soort_van(b):
        return None
    kleur = _kleurverschil(uiterlijk, a, b)
    if gat > max_gat:
        # Lang weg geweest: alleen als de kleding bijna precies gelijk is
        return HERKEN_PRIJS + kleur if kleur is not None and kleur <= HERKEN_DREMPEL else None
    if kleur is not None and kleur > MAX_KLEURVERSCHIL:
        return None
    p, q = per_frame[laatst][a], per_frame[eerst][b]
    groot, klein = max(p.box.maat, q.box.maat), min(p.box.maat, q.box.maat)
    if klein <= 0 or groot / klein > MAX_VERSCHIL:
        return None
    # Waar zou de eerste persoon nu zijn als hij met dezelfde snelheid doorliep?
    vx, vy = snelheid(per_frame, a, laatst - SNELHEID_FRAMES, laatst)
    (xa, ya), (xb, yb) = p.box.midden, q.box.midden
    afstand = min(hypot(xa - xb, ya - yb), hypot(xa + vx * gat - xb, ya + vy * gat - yb)) / groot
    return afstand if afstand <= MAX_AFSTAND + EXTRA_AFSTAND_PER_S * gat / fps else None


def _kleurverschil(uiterlijk: Mapping[int, np.ndarray] | None, a: int, b: int) -> float | None:
    """Verschil in kleding (0 gelijk, 1 totaal anders), of None als een van beide onbekend is."""
    if uiterlijk is None or a not in uiterlijk or b not in uiterlijk:
        return None
    return afstand(uiterlijk[a], uiterlijk[b])


def _tussen(van: Persoon, naar: Persoon, t: float) -> Persoon:
    """Lineair tussen twee personen in (t = 0 is `van`, t = 1 is `naar`)."""
    a, b = van.box, naar.box
    box = Box(*(x + t * (y - x) for x, y in zip(astuple(a), astuple(b), strict=True)))
    return Persoon(
        box,
        van.punten + t * (naar.punten - van.punten),
        min(van.zekerheid, naar.zekerheid),
        van.soort,
    )


def interpoleer(per_frame: PersonenPerFrame, gemeten: dict[int, set[int]]) -> PersonenPerFrame:
    """Vervangt voorspelde posities tussen twee detecties door een rechte lijn ertussen.

    De tracker kan alleen vooruit voorspellen en springt dus bij elke nieuwe detectie; achteraf
    liggen beide detecties vast en loopt het blurvenster (bv. bij een motorrijder) vloeiend door.
    `gemeten` geeft per persoon-id de frames met een echte detectie.
    """
    glad: PersonenPerFrame = {f: dict(p) for f, p in per_frame.items()}
    for i, frames in gemeten.items():
        vast = sorted(frames)
        for begin, einde in pairwise(vast):
            if i not in per_frame.get(begin, {}) or i not in per_frame.get(einde, {}):
                continue
            for frame in range(begin + 1, einde):
                if i in glad.get(frame, {}):
                    glad[frame][i] = _tussen(
                        per_frame[begin][i], per_frame[einde][i], (frame - begin) / (einde - begin)
                    )
    return glad


def snelheid(per_frame: PersonenPerFrame, i: int, begin: int, einde: int) -> tuple[float, float]:
    """Verplaatsing van het midden in pixels per frame van persoon i tussen twee frames."""
    frames = [f for f in range(max(begin, 0), einde + 1) if i in per_frame.get(f, {})]
    if len(frames) < 2:
        return 0.0, 0.0
    (x0, y0), (x1, y1) = (per_frame[f][i].box.midden for f in (frames[0], frames[-1]))
    n = frames[-1] - frames[0]
    return (x1 - x0) / n, (y1 - y0) / n
