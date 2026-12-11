"""Analyse van een hele video: personen detecteren en over frames volgen."""

from collections import defaultdict, deque
from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass
from math import ceil, hypot
from pathlib import Path

import numpy as np

from cloaky.kern.beweging import Beweging
from cloaky.kern.bron import Beeld
from cloaky.kern.detector import Detector, Gemengd
from cloaky.kern.sense import open_bron
from cloaky.kern.tracker import SNELHEID_FRAMES, Tracker, interpoleer, snelheid, verbind
from cloaky.kern.typen import (
    PLAAT_BEGIN,
    Box,
    PersonenPerFrame,
    Persoon,
    bereiken,
    is_kenteken,
)
from cloaky.kern.uiterlijk import handtekening, verklein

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
# Iemand die tot zoveel seconden later met bijna dezelfde kleding terugkomt krijgt hetzelfde id
HERKEN_S = 30.0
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
        return bereiken(self.per_frame)

    def id_op(self, frame: int, x: float, y: float) -> int | None:
        """De persoon op dit punt; bij overlap de kleinste (de voorste in beeld)."""
        treffers = [
            (p.box.breedte * p.box.hoogte, i)
            for i, p in self.per_frame.get(frame, {}).items()
            if p.box.x1 <= x <= p.box.x2 and p.box.y1 <= y <= p.box.y2
        ]
        return min(treffers)[1] if treffers else None


@dataclass(slots=True)
class _Wacht:
    """Een frame in de pijplijn, met zijn detecties die nog lopen (None: niet gedetecteerd)."""

    nummer: int
    personen: Future[list[Persoon]] | None
    kentekens: Future[list[Persoon]] | None
    # Verkleind beeld voor de kleding, alleen bij een detectie van personen
    klein: np.ndarray | None


class _Ritme:
    """Houdt bij wanneer er weer gedetecteerd wordt en wanneer dat over het hele beeld gaat."""

    def __init__(self) -> None:
        self._laatste: int | None = None
        self._ronde: int | None = None

    def aan_de_beurt(self, nummer: int, stap: int) -> bool:
        if self._laatste is not None and nummer - self._laatste < stap:
            return False
        self._laatste = nummer
        return True

    def heel_beeld(self, nummer: int, ronde: int) -> bool:
        if self._ronde is not None and nummer - self._ronde < ronde:
            return False
        self._ronde = nummer
        return True


def _gebieden(bewegend: list[Box], tracker: Tracker, nummer: int) -> list[Box]:
    """Beweging en bekende personen (die kunnen stilstaan) vormen de te bekijken gebieden."""
    return bewegend + [p.box.vergroot(MARGE) for p in tracker.voorspel(nummer).values()]


class _Pijplijn:
    """De toestand van één analyse: frames erin, detecties lopen, volgorde komt eruit."""

    def __init__(
        self,
        detector: Detector | Gemengd,
        kentekens: Detector | None,
        interval: int | None,
        voortgang: Voortgang,
        bereik: tuple[int, int],
        fps: float,
    ) -> None:
        self._detector, self._kentekens = detector, kentekens
        self._interval, self._voortgang = interval, voortgang
        self._begin, self._einde, self._fps = bereik[0], bereik[1], fps
        self._ronde = round(RONDE_S * fps)
        self._plaat_stap, self._plaat_ronde = round(PLAAT_STAP_S * fps), round(PLAAT_RONDE_S * fps)
        self._tracker, self._plaat_tracker = Tracker(), Tracker()
        self._beweging = Beweging()
        self._ritme, self._plaat_ritme = _Ritme(), _Ritme()
        self._per_frame: PersonenPerFrame = {}
        # Frames met een echte detectie per persoon, en waar personen voor het eerst opdoken
        self._gemeten: dict[int, set[int]] = defaultdict(set)
        self._intredes: deque[Box] = deque(maxlen=INTREDES)
        self._wachtend: deque[_Wacht] = deque()
        # Kleuren van de kleding per persoon (som en aantal), voor het herkennen van terugkomers
        self._kleuren: dict[int, tuple[np.ndarray, int]] = {}
        self._tegels, self._schaal = 1.0, 1.0

    def voeg_toe(self, nummer: int, beeld: Beeld) -> bool:
        """Dient een frame in en verwerkt wat klaar moet; False als de gebruiker annuleert."""
        # Elk frame, ook zonder detectie: het achtergrondmodel leert van alles mee
        bewegend = self._beweging.gebieden(beeld)
        detectie, klein = self._detecteer_personen(nummer, beeld, bewegend)
        plaat = self._detecteer_kentekens(nummer, beeld, bewegend)
        self._wachtend.append(_Wacht(nummer, detectie, plaat, klein))
        # Niet meer dan twee beelden per verzoek vooruit, anders loopt het geheugen vol
        while sum(w.personen is not None for w in self._wachtend) > 2 * self._detector.parallel:
            if not self._rond_af():
                return False
        return True

    def leeg(self) -> bool:
        """Verwerkt wat er nog loopt; False als de gebruiker annuleert."""
        while self._wachtend:
            if not self._rond_af():
                return False
        return True

    def uitkomst(self) -> Analyse:
        """Koppelt de sporen en laat elke persoon iets langer doorlopen."""
        uiterlijk = {i: som / n for i, (som, n) in self._kleuren.items()}
        # Ruis (eenmalige twijfelgevallen) verdwijnt: alleen bevestigde personen blijven over
        bevestigd = self._tracker.bevestigd() | {
            PLAAT_BEGIN + i - 1 for i in self._plaat_tracker.bevestigd()
        }
        per_frame = {
            f: {i: p for i, p in ps.items() if i in bevestigd} for f, ps in self._per_frame.items()
        }
        per_frame = verbind(
            interpoleer(per_frame, self._gemeten),
            round(MAX_GAT_S * self._fps),
            self._fps,
            uiterlijk,
            round(HERKEN_S * self._fps),
        )
        return Analyse(
            _verleng(per_frame, round(TIJDSMARGE_S * self._fps)), self._detector.apparaat
        )

    def _detecteer_personen(
        self, nummer: int, beeld: Beeld, bewegend: list[Box]
    ) -> tuple[Future[list[Persoon]] | None, np.ndarray | None]:
        stap = self._interval or min(
            max(ceil(OVERHEAD * self._detector.tegelduur * self._tegels * self._fps), 1),
            MAX_INTERVAL,
        )
        if not self._ritme.aan_de_beurt(nummer, stap):
            return None, None
        alles = self._ritme.heel_beeld(nummer, self._ronde)
        gebieden = _gebieden(bewegend, self._tracker, nummer)
        # Is het rustig, dan kijkt het model naar de plekken waar eerder mensen opdoken
        gebieden += list(self._intredes) if not bewegend else []
        detectie = self._detector.indienen(beeld, None if alles else gebieden)
        self._tegels += GLADDING * (self._detector.laatste_tegels - self._tegels)
        klein, self._schaal = verklein(beeld)
        return detectie, klein

    def _detecteer_kentekens(
        self, nummer: int, beeld: Beeld, bewegend: list[Box]
    ) -> Future[list[Persoon]] | None:
        if not self._kentekens or not self._plaat_ritme.aan_de_beurt(nummer, self._plaat_stap):
            return None
        alles = self._plaat_ritme.heel_beeld(nummer, self._plaat_ronde)
        gebieden = _gebieden(bewegend, self._plaat_tracker, nummer)
        return self._kentekens.indienen(beeld, None if alles else gebieden)

    def _rond_af(self) -> bool:
        """Verwerkt het oudste frame; False als de gebruiker annuleert."""
        wacht = self._wachtend.popleft()
        nummer, personen = wacht.nummer, self._per_frame
        if wacht.personen is None:
            personen[nummer] = self._tracker.voorspel(nummer)
        else:
            personen[nummer] = self._tracker.bijwerken(nummer, wacht.personen.result())
            for i in self._tracker.gemeten:
                if not self._gemeten[i]:
                    self._intredes.append(personen[nummer][i].box.vergroot(MARGE))
                self._gemeten[i].add(nummer)
                if wacht.klein is not None:
                    _onthoud_kleuren(
                        self._kleuren, i, personen[nummer][i], wacht.klein, self._schaal
                    )
        if self._kentekens:
            gevonden = (
                self._plaat_tracker.voorspel(nummer)
                if wacht.kentekens is None
                else self._plaat_tracker.bijwerken(nummer, wacht.kentekens.result())
            )
            for i, kenteken in gevonden.items():
                personen[nummer][PLAAT_BEGIN + i - 1] = kenteken
            if wacht.kentekens is not None:
                for i in self._plaat_tracker.gemeten:
                    self._gemeten[PLAAT_BEGIN + i - 1].add(nummer)
        return self._voortgang(nummer - self._begin + 1, self._einde - self._begin + 1)


def analyseer(
    pad: Path,
    detector: Detector | Gemengd,
    interval: int | None,
    voortgang: Voortgang,
    kentekens: Detector | None = None,
    bereik: tuple[int, int] | None = None,
) -> Analyse | None:
    """Detecteert om de `interval` frames en volgt daartussen; None bij annuleren.

    Decoderen, detecteren en volgen vormen een pijplijn: terwijl het model een paar beelden
    tegelijk verwerkt, decodeert een andere thread alvast verder. Op de fijne schalen kijkt het
    model alleen waar iets beweegt of waar al een persoon is; af en toe gaat het over het hele
    beeld, voor iemand die stilstaat. Zonder interval kiest de analyse zelf het kleinste interval
    waarbij de detectie het tempo van de video bijhoudt. Met een `kentekens`-detector worden
    kentekens op dezelfde manier gezocht en gevolgd, maar minder vaak; ze krijgen ids vanaf
    PLAAT_BEGIN. Met `bereik` (eerste en laatste frame) wordt alleen dat stuk geanalyseerd.
    """
    with open_bron(pad) as bron:
        begin = bereik[0] if bereik else 0
        einde = min(bereik[1], bron.aantal - 1) if bereik else bron.aantal - 1
        pijplijn = _Pijplijn(detector, kentekens, interval, voortgang, (begin, einde), bron.fps)
        with bron.vooruit(begin) as frames:
            for nummer, beeld in frames:
                if nummer > einde:
                    break
                if not pijplijn.voeg_toe(nummer, beeld):
                    return None
        if not pijplijn.leeg():
            return None
    return pijplijn.uitkomst()


def voeg_samen(oud: Analyse | None, nieuw: Analyse, bereik: tuple[int, int]) -> Analyse:
    """Zet de analyse van een stuk (`bereik`, eerste en laatste frame) in de eerdere analyse.

    De frames van dat stuk worden vervangen; de nieuwe ids schuiven op, zodat ze niet botsen met
    die van personen en kentekens buiten het stuk.
    """
    if oud is None:
        return nieuw
    ids = {i for personen in oud.per_frame.values() for i in personen}
    personen_op = max((i for i in ids if not is_kenteken(i)), default=0)
    kentekens_op = max((i - PLAAT_BEGIN + 1 for i in ids if is_kenteken(i)), default=0)

    def verschoven(i: int) -> int:
        return i + (kentekens_op if is_kenteken(i) else personen_op)

    samen: PersonenPerFrame = {
        f: p for f, p in oud.per_frame.items() if not bereik[0] <= f <= bereik[1]
    }
    for frame, personen in nieuw.per_frame.items():
        samen[frame] = {verschoven(i): p for i, p in personen.items()}
    return Analyse(samen, nieuw.apparaat)


def _onthoud_kleuren(
    kleuren: dict[int, tuple[np.ndarray, int]],
    i: int,
    persoon: Persoon,
    klein: np.ndarray,
    schaal: float,
) -> None:
    """Telt de kleding van een persoon in een echte detectie mee in zijn gemiddelde."""
    kleur = handtekening(klein, persoon.box, schaal)
    if kleur is not None:
        som, aantal = kleuren.get(i, (np.zeros_like(kleur), 0))
        kleuren[i] = (som + kleur, aantal + 1)


def _verleng(per_frame: PersonenPerFrame, marge: int) -> PersonenPerFrame:
    """Laat elke persoon `marge` frames langer doorlopen vóór zijn eerste en na zijn laatste frame.

    Hij schuift door met zijn snelheid (hooguit MAX_DOORLOOP afmetingen), zodat een late of
    vroeg gestopte detectie bij iemand in beweging niet tot een herkenbaar beeld leidt.
    """
    uitgebreid: PersonenPerFrame = defaultdict(dict, {f: dict(p) for f, p in per_frame.items()})
    for i, (eerste, laatste) in bereiken(per_frame).items():
        vx, vy = snelheid(per_frame, i, eerste, eerste + SNELHEID_FRAMES)
        for frame in range(max(eerste - marge, 0), eerste):
            uitgebreid[frame].setdefault(i, _doorloop(per_frame[eerste][i], vx, vy, frame - eerste))
        vx, vy = snelheid(per_frame, i, laatste - SNELHEID_FRAMES, laatste)
        for frame in range(laatste + 1, laatste + marge + 1):
            uitgebreid[frame].setdefault(
                i, _doorloop(per_frame[laatste][i], vx, vy, frame - laatste)
            )
    return dict(uitgebreid)


def _doorloop(persoon: Persoon, vx: float, vy: float, frames: int) -> Persoon:
    """De persoon `frames` frames verderop (negatief = eerder), met een begrensde verplaatsing."""
    dx, dy = vx * frames, vy * frames
    grens = MAX_DOORLOOP * persoon.box.maat
    lengte = hypot(dx, dy)
    schaal = min(1.0, grens / lengte) if lengte else 1.0
    return persoon.verschuif(dx * schaal, dy * schaal)
