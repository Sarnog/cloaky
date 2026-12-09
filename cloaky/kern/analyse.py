"""Analyse van een hele video: personen detecteren en over frames volgen."""

from collections import defaultdict, deque
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from math import ceil
from pathlib import Path
from time import perf_counter

from cloaky.kern.bron import Beeld, Videobron
from cloaky.kern.detector import Detector
from cloaky.kern.tracker import Tracker
from cloaky.kern.typen import PersonenPerFrame, Persoon

# Een persoon wordt zoveel seconden vóór en na zijn eerste en laatste detectie al geblurd,
# zodat een gemiste detectie aan de rand van een track niet tot herkenbaar beeld leidt
TIJDSMARGE_S = 0.5

# Bij automatische keuze wordt er minstens om de zoveel frames gedetecteerd
MAX_INTERVAL = 6
# Aandeel van de laatste meting in de gemiddelde detectietijd
GLADDING = 0.3

# Meldt (gedaan, totaal) en geeft False terug als de gebruiker annuleert
Voortgang = Callable[[int, int], bool]


@dataclass(frozen=True)
class Analyse:
    per_frame: PersonenPerFrame
    # Apparaat dat de detectie deed, voor weergave in de app
    apparaat: str

    def bereiken(self) -> dict[int, tuple[int, int]]:
        """Per persoon-id het eerste en laatste frame waarin die voorkomt."""
        bereik: dict[int, tuple[int, int]] = {}
        for frame, personen in sorted(self.per_frame.items()):
            for i in personen:
                bereik[i] = (bereik.get(i, (frame, frame))[0], frame)
        return bereik

    def id_op(self, frame: int, x: float, y: float) -> int | None:
        """De persoon op dit punt; bij overlap de kleinste (de voorste in beeld)."""
        treffers = [
            (p.box.breedte * p.box.hoogte, i)
            for i, p in self.per_frame.get(frame, {}).items()
            if p.box.x1 <= x <= p.box.x2 and p.box.y1 <= y <= p.box.y2
        ]
        return min(treffers)[1] if treffers else None


def analyseer(
    pad: Path, detector: Detector, interval: int | None, voortgang: Voortgang
) -> Analyse | None:
    """Detecteert om de `interval` frames en volgt daartussen; None bij annuleren.

    Decoderen, detecteren en volgen vormen een pijplijn: terwijl het model een paar beelden
    tegelijk verwerkt, decodeert een andere thread alvast verder. Zonder interval kiest de
    analyse zelf het kleinste interval waarbij de detectie het tempo van de video bijhoudt: een
    snelle pc detecteert elk frame, een trage om de paar frames.
    """
    tracker = Tracker()
    per_frame: PersonenPerFrame = {}
    # Frames in volgorde, met hun detectie die nog loopt (of None als er niet gedetecteerd wordt)
    wachtend: deque[tuple[int, Future[tuple[list[Persoon], float]] | None]] = deque()
    stap = interval or 1
    duur = 0.0
    laatste: int | None = None

    def rond_af() -> bool:
        """Verwerkt het oudste frame; False als de gebruiker annuleert."""
        nonlocal stap, duur
        nummer, detectie = wachtend.popleft()
        if detectie is None:
            per_frame[nummer] = tracker.voorspel(nummer)
        else:
            personen, meting = detectie.result()
            per_frame[nummer] = tracker.bijwerken(nummer, personen)
            # Parallelle verzoeken delen de rekentijd: de doorvoer per detectie is korter
            meting /= detector.parallel
            duur = meting if duur == 0 else duur + GLADDING * (meting - duur)
            if interval is None:
                stap = min(max(ceil(duur * bron.fps), 1), MAX_INTERVAL)
        return voortgang(nummer + 1, bron.aantal)

    with (
        Videobron(pad) as bron,
        bron.vooruit() as frames,
        ThreadPoolExecutor(detector.parallel) as pool,
    ):
        for nummer, beeld in frames:
            detecteer = laatste is None or nummer - laatste >= stap
            if detecteer:
                laatste = nummer
            wachtend.append((nummer, pool.submit(_getimed, detector, beeld) if detecteer else None))
            # Niet meer dan twee beelden per verzoek vooruit, anders loopt het geheugen vol
            while sum(d is not None for _, d in wachtend) > 2 * detector.parallel:
                if not rond_af():
                    pool.shutdown(cancel_futures=True)
                    return None
        while wachtend:
            if not rond_af():
                pool.shutdown(cancel_futures=True)
                return None
        marge = round(TIJDSMARGE_S * bron.fps)
    return Analyse(_verleng(per_frame, marge), detector.apparaat)


def _getimed(detector: Detector, beeld: Beeld) -> tuple[list[Persoon], float]:
    """Detecteert en meet hoe lang dat duurde, voor het automatische interval."""
    start = perf_counter()
    return detector.detecteer(beeld), perf_counter() - start


def _verleng(per_frame: PersonenPerFrame, marge: int) -> PersonenPerFrame:
    """Houdt elke persoon `marge` frames langer op zijn eerste en laatste positie."""
    uitgebreid: PersonenPerFrame = defaultdict(dict, {f: dict(p) for f, p in per_frame.items()})
    eerste: dict[int, int] = {}
    laatste: dict[int, int] = {}
    for frame, personen in sorted(per_frame.items()):
        for i in personen:
            eerste.setdefault(i, frame)
            laatste[i] = frame
    for i in eerste:
        for frame in range(max(eerste[i] - marge, 0), eerste[i]):
            uitgebreid[frame].setdefault(i, per_frame[eerste[i]][i])
        for frame in range(laatste[i] + 1, laatste[i] + marge + 1):
            uitgebreid[frame].setdefault(i, per_frame[laatste[i]][i])
    return dict(uitgebreid)
