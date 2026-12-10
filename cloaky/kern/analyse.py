"""Analyse van een hele video: personen detecteren en over frames volgen."""

from collections import defaultdict, deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from math import ceil, hypot
from pathlib import Path

from cloaky.kern.beweging import Beweging
from cloaky.kern.detector import Detector, Gemengd
from cloaky.kern.sense import open_bron
from cloaky.kern.tracker import SNELHEID_FRAMES, Tracker, interpoleer, snelheid, verbind
from cloaky.kern.typen import PLAAT_BEGIN, Box, PersonenPerFrame, Persoon

# Een persoon wordt zoveel seconden vóór en na zijn eerste en laatste detectie al geblurd,
# zodat een gemiste detectie aan de rand van een track niet tot herkenbaar beeld leidt
TIJDSMARGE_S = 1.0
# Sporen die binnen zoveel seconden na elkaar beginnen en eindigen worden als één persoon gezien
MAX_GAT_S = 2.0
# Zoveel plekken waar personen voor het eerst opdoken blijven bewaakt in rustige beelden
INTREDES = 6
# Vóór en na een spoor loopt de blur door met de snelheid van de persoon, maar niet verder dan dit
# aantal afmetingen (lichaamshoogtes, of kentekenbreedtes)
MAX_DOORLOOP = 1.5

# Bij automatische keuze wordt er minstens om de zoveel frames gedetecteerd
MAX_INTERVAL = 6
# Decoderen en volgen kosten ook tijd naast de gemeten rekentijd van het model
OVERHEAD = 1.5
# Aandeel van de laatste meting in het gemiddelde aantal tegels per detectie
GLADDING = 0.3
# Om de zoveel seconden gaat het model over het hele beeld, ook waar niets beweegt
RONDE_S = 3.0
# Kentekens worden minder vaak gezocht dan personen (ze zijn klein en het model is een extra
# last): om de zoveel seconden op beweging en bekende plekken, en over het hele beeld
PLAAT_STAP_S = 1.0
PLAAT_RONDE_S = 5.0
# Marge rondom een bekende persoon waarin het model blijft kijken, als fractie van zijn afmetingen
MARGE = 0.3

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
    pad: Path,
    detector: Detector | Gemengd,
    interval: int | None,
    voortgang: Voortgang,
    kentekens: Detector | None = None,
) -> Analyse | None:
    """Detecteert om de `interval` frames en volgt daartussen; None bij annuleren.

    Decoderen, detecteren en volgen vormen een pijplijn: terwijl het model een paar beelden
    tegelijk verwerkt, decodeert een andere thread alvast verder. Op de fijne schalen kijkt het
    model alleen waar iets beweegt of waar al een persoon is; af en toe gaat het over het hele
    beeld, voor iemand die stilstaat. Zonder interval kiest de analyse zelf het kleinste interval
    waarbij de detectie het tempo van de video bijhoudt. Met een `kentekens`-detector worden
    kentekens op dezelfde manier gezocht en gevolgd, maar minder vaak; ze krijgen ids vanaf
    PLAAT_BEGIN.
    """
    tracker, plaat_tracker = Tracker(), Tracker()
    beweging = Beweging()
    per_frame: PersonenPerFrame = {}
    # Frames met een echte detectie per persoon, en waar personen voor het eerst opdoken
    gemeten: dict[int, set[int]] = defaultdict(set)
    intredes: deque[Box] = deque(maxlen=INTREDES)
    # Frames in volgorde, met hun detectie die nog loopt (of None als er niet gedetecteerd wordt)
    wachtend: deque[tuple[int, Future[list[Persoon]] | None, Future[list[Persoon]] | None]] = (
        deque()
    )
    laatste: int | None = None
    laatste_ronde: int | None = None
    laatste_plaat: int | None = None
    laatste_plaat_ronde: int | None = None
    tegels = 1.0

    def rond_af() -> bool:
        """Verwerkt het oudste frame; False als de gebruiker annuleert."""
        nummer, detectie, plaat = wachtend.popleft()
        if detectie is None:
            per_frame[nummer] = tracker.voorspel(nummer)
        else:
            per_frame[nummer] = tracker.bijwerken(nummer, detectie.result())
            for i in tracker.gemeten:
                if not gemeten[i]:
                    intredes.append(per_frame[nummer][i].box.vergroot(MARGE))
                gemeten[i].add(nummer)
        if kentekens:
            gevonden = (
                plaat_tracker.voorspel(nummer)
                if plaat is None
                else plaat_tracker.bijwerken(nummer, plaat.result())
            )
            for i, kenteken in gevonden.items():
                per_frame[nummer][PLAAT_BEGIN + i - 1] = kenteken
            if plaat is not None:
                for i in plaat_tracker.gemeten:
                    gemeten[PLAAT_BEGIN + i - 1].add(nummer)
        return voortgang(nummer + 1, bron.aantal)

    with open_bron(pad) as bron, bron.vooruit() as frames:
        ronde = round(RONDE_S * bron.fps)
        plaat_stap, plaat_ronde = round(PLAAT_STAP_S * bron.fps), round(PLAAT_RONDE_S * bron.fps)
        for nummer, beeld in frames:
            # Elk frame, ook zonder detectie: het achtergrondmodel leert van alles mee
            bewegend = beweging.gebieden(beeld)
            stap = interval or min(
                max(ceil(OVERHEAD * detector.tegelduur * tegels * bron.fps), 1), MAX_INTERVAL
            )
            if laatste is None or nummer - laatste >= stap:
                laatste = nummer
                alles = laatste_ronde is None or nummer - laatste_ronde >= ronde
                if alles:
                    laatste_ronde = nummer
                # Beweging en bekende personen (die kunnen stilstaan) vormen de te bekijken gebieden
                gebieden = bewegend + [
                    p.box.vergroot(MARGE) for p in tracker.voorspel(nummer).values()
                ]
                # Is het rustig, dan kijkt het model naar de plekken waar eerder mensen opdoken
                gebieden += list(intredes) if not bewegend else []
                detectie = detector.indienen(beeld, None if alles else gebieden)
                tegels += GLADDING * (detector.laatste_tegels - tegels)
            else:
                detectie = None
            plaat = None
            if kentekens and (laatste_plaat is None or nummer - laatste_plaat >= plaat_stap):
                laatste_plaat = nummer
                alles = laatste_plaat_ronde is None or nummer - laatste_plaat_ronde >= plaat_ronde
                if alles:
                    laatste_plaat_ronde = nummer
                gebieden = bewegend + [
                    p.box.vergroot(MARGE) for p in plaat_tracker.voorspel(nummer).values()
                ]
                plaat = kentekens.indienen(beeld, None if alles else gebieden)
            wachtend.append((nummer, detectie, plaat))
            # Niet meer dan twee beelden per verzoek vooruit, anders loopt het geheugen vol
            while sum(d is not None for _, d, _ in wachtend) > 2 * detector.parallel:
                if not rond_af():
                    return None
        while wachtend:
            if not rond_af():
                return None
        marge = round(TIJDSMARGE_S * bron.fps)
        max_gat = round(MAX_GAT_S * bron.fps)
        fps = bron.fps
    # Ruis (eenmalige twijfelgevallen) verdwijnt: alleen bevestigde personen blijven over
    bevestigd = tracker.bevestigd() | {PLAAT_BEGIN + i - 1 for i in plaat_tracker.bevestigd()}
    per_frame = {f: {i: p for i, p in ps.items() if i in bevestigd} for f, ps in per_frame.items()}
    per_frame = verbind(interpoleer(per_frame, gemeten), max_gat, fps)
    return Analyse(_verleng(per_frame, marge), detector.apparaat)


def _verleng(per_frame: PersonenPerFrame, marge: int) -> PersonenPerFrame:
    """Laat elke persoon `marge` frames langer doorlopen vóór zijn eerste en na zijn laatste frame.

    Hij schuift door met zijn snelheid (hooguit MAX_DOORLOOP afmetingen), zodat een late of
    vroeg gestopte detectie bij iemand in beweging niet tot een herkenbaar beeld leidt.
    """
    uitgebreid: PersonenPerFrame = defaultdict(dict, {f: dict(p) for f, p in per_frame.items()})
    eerste: dict[int, int] = {}
    laatste: dict[int, int] = {}
    for frame, personen in sorted(per_frame.items()):
        for i in personen:
            eerste.setdefault(i, frame)
            laatste[i] = frame
    for i in eerste:
        vx, vy = snelheid(per_frame, i, eerste[i], eerste[i] + SNELHEID_FRAMES)
        for frame in range(max(eerste[i] - marge, 0), eerste[i]):
            uitgebreid[frame].setdefault(
                i, _doorloop(per_frame[eerste[i]][i], vx, vy, frame - eerste[i])
            )
        vx, vy = snelheid(per_frame, i, laatste[i] - SNELHEID_FRAMES, laatste[i])
        for frame in range(laatste[i] + 1, laatste[i] + marge + 1):
            uitgebreid[frame].setdefault(
                i, _doorloop(per_frame[laatste[i]][i], vx, vy, frame - laatste[i])
            )
    return dict(uitgebreid)


def _doorloop(persoon: Persoon, vx: float, vy: float, frames: int) -> Persoon:
    """De persoon `frames` frames verderop (negatief = eerder), met een begrensde verplaatsing."""
    dx, dy = vx * frames, vy * frames
    grens = MAX_DOORLOOP * persoon.box.maat
    lengte = hypot(dx, dy)
    schaal = min(1.0, grens / lengte) if lengte else 1.0
    return persoon.verschuif(dx * schaal, dy * schaal)
