"""Analyse van een hele video: personen detecteren en over frames volgen."""

from collections import defaultdict, deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from math import ceil
from pathlib import Path

from cloaky.kern.beweging import Beweging
from cloaky.kern.detector import Detector, Gemengd
from cloaky.kern.sense import open_bron
from cloaky.kern.tracker import Tracker, verbind
from cloaky.kern.typen import PersonenPerFrame, Persoon

# Een persoon wordt zoveel seconden vóór en na zijn eerste en laatste detectie al geblurd,
# zodat een gemiste detectie aan de rand van een track niet tot herkenbaar beeld leidt
TIJDSMARGE_S = 1.0
# Sporen die binnen zoveel seconden na elkaar beginnen en eindigen worden als één persoon gezien
MAX_GAT_S = 2.0

# Bij automatische keuze wordt er minstens om de zoveel frames gedetecteerd
MAX_INTERVAL = 6
# Decoderen en volgen kosten ook tijd naast de gemeten rekentijd van het model
OVERHEAD = 1.5
# Aandeel van de laatste meting in het gemiddelde aantal tegels per detectie
GLADDING = 0.3
# Om de zoveel seconden gaat het model over het hele beeld, ook waar niets beweegt
RONDE_S = 3.0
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
    pad: Path, detector: Detector | Gemengd, interval: int | None, voortgang: Voortgang
) -> Analyse | None:
    """Detecteert om de `interval` frames en volgt daartussen; None bij annuleren.

    Decoderen, detecteren en volgen vormen een pijplijn: terwijl het model een paar beelden
    tegelijk verwerkt, decodeert een andere thread alvast verder. Op de fijne schalen kijkt het
    model alleen waar iets beweegt of waar al een persoon is; af en toe gaat het over het hele
    beeld, voor iemand die stilstaat. Zonder interval kiest de analyse zelf het kleinste interval
    waarbij de detectie het tempo van de video bijhoudt.
    """
    tracker = Tracker()
    beweging = Beweging()
    per_frame: PersonenPerFrame = {}
    # Frames in volgorde, met hun detectie die nog loopt (of None als er niet gedetecteerd wordt)
    wachtend: deque[tuple[int, Future[list[Persoon]] | None]] = deque()
    laatste: int | None = None
    laatste_ronde: int | None = None
    tegels = 1.0

    def rond_af() -> bool:
        """Verwerkt het oudste frame; False als de gebruiker annuleert."""
        nummer, detectie = wachtend.popleft()
        if detectie is None:
            per_frame[nummer] = tracker.voorspel(nummer)
        else:
            per_frame[nummer] = tracker.bijwerken(nummer, detectie.result())
        return voortgang(nummer + 1, bron.aantal)

    with open_bron(pad) as bron, bron.vooruit() as frames:
        ronde = round(RONDE_S * bron.fps)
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
                wachtend.append((nummer, detector.indienen(beeld, None if alles else gebieden)))
                tegels += GLADDING * (detector.laatste_tegels - tegels)
            else:
                wachtend.append((nummer, None))
            # Niet meer dan twee beelden per verzoek vooruit, anders loopt het geheugen vol
            while sum(d is not None for _, d in wachtend) > 2 * detector.parallel:
                if not rond_af():
                    return None
        while wachtend:
            if not rond_af():
                return None
        marge = round(TIJDSMARGE_S * bron.fps)
        max_gat = round(MAX_GAT_S * bron.fps)
        fps = bron.fps
    # Ruis (eenmalige twijfelgevallen) verdwijnt: alleen bevestigde personen blijven over
    bevestigd = tracker.bevestigd()
    per_frame = {f: {i: p for i, p in ps.items() if i in bevestigd} for f, ps in per_frame.items()}
    per_frame = verbind(per_frame, max_gat, fps)
    return Analyse(_verleng(per_frame, marge), detector.apparaat)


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
