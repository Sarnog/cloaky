"""Analyse van een hele video: personen detecteren en over frames volgen."""

from collections import defaultdict, deque
from collections.abc import Callable, Iterable, Iterator, Sequence
from concurrent.futures import Future
from contextlib import AbstractContextManager
from dataclasses import dataclass
from math import ceil, hypot
from pathlib import Path

import numpy as np

from cloaky.kern.beweging import Beweging
from cloaky.kern.bron import Beeld, Bron
from cloaky.kern.detector import Detector, Gemengd
from cloaky.kern.draad import vooruit_lezen
from cloaky.kern.hardware import frames_in_budget
from cloaky.kern.sense import open_bron
from cloaky.kern.tracker import SNELHEID_FRAMES, Tracker, interpoleer, snelheid, verbind
from cloaky.kern.typen import Box, PersonenPerFrame, Persoon, Soort, bereiken, soort_van, volgnummer
from cloaky.kern.uiterlijk import handtekening, verklein

# Een persoon wordt zoveel seconden vóór en na zijn eerste en laatste detectie al geblurd,
# zodat een gemiste detectie aan de rand van een track niet tot herkenbaar beeld leidt
TIJDSMARGE_S = 1.0
# Sporen die binnen zoveel seconden na elkaar beginnen en eindigen worden als één persoon gezien
MAX_GAT_S = 2.0
# Zoveel frames loopt de bewegingsdetectie hooguit vooruit (minder bij weinig geheugen, tot
# 1/DEEL_BEWEGING van het geheugen)
VOORUIT_BEWEGING = 3
DEEL_BEWEGING = 32
# Zoveel plekken waar personen voor het eerst opdoken blijven bewaakt in rustige beelden
INTREDES = 6
# Vóór en na een spoor loopt de blur door met de snelheid van de persoon, maar niet verder dan dit
# aantal afmetingen (lichaamshoogtes, kentekenbreedtes, voertuigafmetingen)
MAX_DOORLOOP = 1.5

# Bij automatische keuze wordt er minstens om de zoveel frames gedetecteerd
MAX_INTERVAL = 6
# Zolang er iets beweegt, wordt er minstens om de zoveel frames gedetecteerd: iemand die kort in
# beeld is of half verborgen loopt, wordt anders tussen twee detecties gemist (gemeten op de
# laptop: bij een interval van 5 bleven 20 beelden van een passerende persoon onbedekt, bij 2 geen)
MAX_INTERVAL_BEWEGING = 2
# Decoderen en volgen kosten ook tijd naast de gemeten rekentijd van het model
OVERHEAD = 1.5
# Aandeel van de laatste meting in het gemiddelde aantal tegels per detectie
GLADDING = 0.3
# Om de zoveel seconden gaat het model over het hele beeld, ook waar niets beweegt
RONDE_S = 3.0
# Kentekens en voertuigen worden minder vaak gezocht dan personen (het zijn extra modellen):
# om de zoveel seconden op beweging en bekende plekken, en over het hele beeld
EXTRA_STAP_S = 1.0
EXTRA_RONDE_S = 5.0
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


# Voor een export met alleen handmatige maskers: geen automatisch gevonden personen
LEGE_ANALYSE = Analyse({}, "-")


@dataclass(slots=True)
class _Wacht:
    """Een frame in de pijplijn, met zijn detecties die nog lopen (None: niet gedetecteerd)."""

    nummer: int
    personen: Future[list[Persoon]] | None
    # Per extra detector (kentekens, voertuigen) zijn detecties, in de volgorde van de zoekers
    extra: list[Future[list[Persoon]] | None]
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


def _automatische_stap(rekentijd_per_frame: float, beweging: bool) -> int:
    """Om de hoeveel frames gedetecteerd wordt: het kleinste interval waarbij de detectie het
    tempo van de video bijhoudt, maar bij beweging nooit groter dan MAX_INTERVAL_BEWEGING."""
    stap = min(max(ceil(OVERHEAD * rekentijd_per_frame), 1), MAX_INTERVAL)
    return min(stap, MAX_INTERVAL_BEWEGING) if beweging else stap


def _gebieden(bewegend: list[Box], trackers: Iterable[Tracker], nummer: int) -> list[Box]:
    """Beweging en bekende objecten (die kunnen stilstaan) vormen de te bekijken gebieden."""
    bekend = (p for tracker in trackers for p in tracker.voorspel(nummer).values())
    return bewegend + [p.box.vergroot(MARGE) for p in bekend]


class _Zoeker:
    """Een extra detector (kentekens of voertuigen) met eigen ritme en een tracker per soort."""

    def __init__(self, detector: Detector, soorten: frozenset[Soort], fps: float) -> None:
        self.detector = detector
        self._trackers = {soort: Tracker() for soort in detector.soorten & soorten}
        self._ritme = _Ritme()
        self._stap, self._ronde = round(EXTRA_STAP_S * fps), round(EXTRA_RONDE_S * fps)

    def zoek(self, nummer: int, beeld: Beeld, bewegend: list[Box]) -> Future[list[Persoon]] | None:
        """Zet een detectie klaar als het weer tijd is (anders None)."""
        if not self._ritme.aan_de_beurt(nummer, self._stap):
            return None
        alles = self._ritme.heel_beeld(nummer, self._ronde)
        gebieden = _gebieden(bewegend, self._trackers.values(), nummer)
        return self.detector.indienen(beeld, None if alles else gebieden)

    def verwerk(
        self, nummer: int, gevonden: list[Persoon] | None
    ) -> tuple[dict[int, Persoon], set[int]]:
        """De objecten van dit frame op hun id, en welke daarvan echt gedetecteerd zijn."""
        objecten: dict[int, Persoon] = {}
        gemeten: set[int] = set()
        for soort, tracker in self._trackers.items():
            if gevonden is None:
                bij = tracker.voorspel(nummer)
            else:
                bij = tracker.bijwerken(nummer, [d for d in gevonden if d.soort is soort])
                gemeten |= {soort.id_van(i) for i in tracker.gemeten}
            objecten |= {soort.id_van(i): p for i, p in bij.items()}
        return objecten, gemeten

    def bevestigd(self) -> set[int]:
        return {soort.id_van(i) for soort, t in self._trackers.items() for i in t.bevestigd()}


class _Pijplijn:
    """De toestand van één analyse: frames erin, detecties lopen, volgorde komt eruit."""

    def __init__(
        self,
        detector: Detector | Gemengd,
        zoekers: list[_Zoeker],
        interval: int | None,
        voortgang: Voortgang,
        bereik: tuple[int, int],
        fps: float,
    ) -> None:
        self._detector, self._zoekers = detector, zoekers
        self._interval, self._voortgang = interval, voortgang
        self._begin, self._einde, self._fps = bereik[0], bereik[1], fps
        self._ronde = round(RONDE_S * fps)
        self._tracker = Tracker()
        self._ritme = _Ritme()
        self._per_frame: PersonenPerFrame = {}
        # Frames met een echte detectie per persoon, en waar personen voor het eerst opdoken
        self._gemeten: dict[int, set[int]] = defaultdict(set)
        self._intredes: deque[Box] = deque(maxlen=INTREDES)
        self._wachtend: deque[_Wacht] = deque()
        # Kleuren van de kleding per persoon (som en aantal), voor het herkennen van terugkomers
        self._kleuren: dict[int, tuple[np.ndarray, int]] = {}
        self._tegels, self._schaal = 1.0, 1.0

    def voeg_toe(self, nummer: int, beeld: Beeld, bewegend: list[Box]) -> bool:
        """Dient een frame in en verwerkt wat klaar moet; False als de gebruiker annuleert."""
        detectie, klein = self._detecteer_personen(nummer, beeld, bewegend)
        extra = [zoeker.zoek(nummer, beeld, bewegend) for zoeker in self._zoekers]
        self._wachtend.append(_Wacht(nummer, detectie, extra, klein))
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
        bevestigd = self._tracker.bevestigd().union(*(z.bevestigd() for z in self._zoekers))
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
        stap = self._interval or _automatische_stap(
            self._detector.tegelduur * self._tegels * self._fps, bool(bewegend)
        )
        if not self._ritme.aan_de_beurt(nummer, stap):
            return None, None
        alles = self._ritme.heel_beeld(nummer, self._ronde)
        gebieden = _gebieden(bewegend, [self._tracker], nummer)
        # Is het rustig, dan kijkt het model naar de plekken waar eerder mensen opdoken
        gebieden += list(self._intredes) if not bewegend else []
        detectie = self._detector.indienen(beeld, None if alles else gebieden)
        self._tegels += GLADDING * (self._detector.laatste_tegels - self._tegels)
        klein, self._schaal = verklein(beeld)
        return detectie, klein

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
        for zoeker, toezegging in zip(self._zoekers, wacht.extra, strict=True):
            objecten, gemeten = zoeker.verwerk(nummer, toezegging.result() if toezegging else None)
            personen[nummer] |= objecten
            for i in gemeten:
                self._gemeten[i].add(nummer)
        return self._voortgang(nummer - self._begin + 1, self._einde - self._begin + 1)


def _met_beweging(
    frames: Iterator[tuple[int, Beeld]], bron: Bron
) -> AbstractContextManager[Iterator[tuple[int, Beeld, list[Box]]]]:
    """Voegt per frame de bewegende gebieden toe, op een eigen thread.

    Het achtergrondmodel leert van elk frame en moet ze dus allemaal op volgorde zien; juist
    daarom hoort het hier, naast het decoderen, en niet bij de aanvoer van het model: de
    hoofdthread (die ook de tegels klaarzet) was er een derde van de tijd mee bezig.
    """
    beweging = Beweging()
    diepte = frames_in_budget(bron.breedte * bron.hoogte * 3, DEEL_BEWEGING, 1, VOORUIT_BEWEGING)
    return vooruit_lezen(((n, b, beweging.gebieden(b)) for n, b in frames), diepte)


def analyseer(
    pad: Path,
    detector: Detector | Gemengd,
    interval: int | None,
    voortgang: Voortgang,
    extra: Sequence[Detector] = (),
    soorten: frozenset[Soort] = frozenset(Soort),
    bereik: tuple[int, int] | None = None,
) -> Analyse | None:
    """Detecteert om de `interval` frames en volgt daartussen; None bij annuleren.

    Decoderen, detecteren en volgen vormen een pijplijn: terwijl het model een paar beelden
    tegelijk verwerkt, decodeert een andere thread alvast verder. Op de fijne schalen kijkt het
    model alleen waar iets beweegt of waar al een persoon is; af en toe gaat het over het hele
    beeld, voor iemand die stilstaat. Zonder interval kiest de analyse zelf het kleinste interval
    waarbij de detectie het tempo van de video bijhoudt. Met `extra` detectors (kentekens,
    voertuigen) worden die op dezelfde manier gezocht en gevolgd, maar minder vaak; van wat ze
    vinden telt alleen wat in `soorten` zit, en elke soort heeft zijn eigen id-reeks (zie Soort).
    Met `bereik` (eerste en laatste frame) wordt alleen dat stuk geanalyseerd.
    """
    with open_bron(pad) as bron:
        begin = bereik[0] if bereik else 0
        einde = min(bereik[1], bron.aantal - 1) if bereik else bron.aantal - 1
        zoekers = [_Zoeker(d, soorten, bron.fps) for d in extra if d.soorten & soorten]
        pijplijn = _Pijplijn(detector, zoekers, interval, voortgang, (begin, einde), bron.fps)
        with bron.vooruit(begin) as frames, _met_beweging(frames, bron) as bewogen:
            for nummer, beeld, bewegend in bewogen:
                if nummer > einde:
                    break
                if not pijplijn.voeg_toe(nummer, beeld, bewegend):
                    return None
        if not pijplijn.leeg():
            return None
    return pijplijn.uitkomst()


def voeg_samen(oud: Analyse | None, nieuw: Analyse, bereik: tuple[int, int]) -> Analyse:
    """Zet de analyse van een stuk (`bereik`, eerste en laatste frame) in de eerdere analyse.

    De frames van dat stuk worden vervangen; de nieuwe ids schuiven op, zodat ze niet botsen met
    die van objecten buiten het stuk.
    """
    if oud is None:
        return nieuw
    # Per soort het hoogste volgnummer dat al in gebruik is
    in_gebruik: dict[Soort, int] = defaultdict(int)
    for personen in oud.per_frame.values():
        for i in personen:
            in_gebruik[soort_van(i)] = max(in_gebruik[soort_van(i)], volgnummer(i))

    def verschoven(i: int) -> int:
        return i + in_gebruik[soort_van(i)]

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
