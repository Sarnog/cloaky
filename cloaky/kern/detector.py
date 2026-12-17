"""YOLO26 via OpenVINO: per frame alle personen (met lichaamspunten), kentekens en voertuigen."""

import json
import threading
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum
from functools import cache
from importlib.resources import files
from math import ceil
from pathlib import Path
from statistics import mean
from time import perf_counter

import cv2
import numpy as np
import openvino as ov
from openvino import Layout, Type
from openvino.preprocess import ColorFormat, PrePostProcessor

from cloaky import teksten
from cloaky.kern.bron import Beeld
from cloaky.kern.logboek import datamap
from cloaky.kern.typen import AANTAL_PUNTEN, Box, Persoon, Soort

# Het snelle (n) en het nauwkeurige (s) model; s is ruim twee keer trager maar vindt meer personen
MODEL_SNEL = "yolo26n-pose.xml"
MODEL_NAUWKEURIG = "yolo26s-pose.xml"
# Kentekenmodel (YOLOv9-t, MIT, open-image-models): per kenteken een box, geen lichaamspunten
MODEL_KENTEKEN = "kentekens-yolo9-t-640.xml"
# Kentekens onder deze zekerheid van het model worden niet bekeken
MIN_KENTEKEN = 0.3
# Voertuigmodel: het gewone YOLO26n (COCO) naast het pose-model; alleen de klassen hieronder tellen
MODEL_VOERTUIG = "yolo26n.xml"
MIN_VOERTUIG = 0.35
# COCO-klassen van het voertuigmodel; een brommer valt onder motorfiets, een bus onder vracht
VOERTUIG_SOORTEN = {
    1: Soort.FIETS,
    2: Soort.AUTO,
    3: Soort.MOTOR,
    5: Soort.VRACHT,
    7: Soort.VRACHT,
}
# Het model is op 640x640 geëxporteerd; andere formaten krijgen grijze randen (letterbox)
INVOER = 640
GRIJS = 114
# Boxen onder deze score van het model worden niet eens bekeken; de tracker beslist verder op de
# zekerheid (box maal lichaamspunten) wie een nieuwe persoon mag starten en wie alleen een
# bestaande mag vasthouden
MIN_BOX = 0.12
# Een persoon heeft minstens zoveel goed zichtbare lichaamspunten: dat weert lampen en bomen
MIN_PUNT = 0.5
MIN_ZICHTBAAR = 7
# Het beeld gaat op meerdere schalen door het model, omdat een persoon op afstand pas op (bijna)
# volle resolutie herkend wordt en een persoon vlakbij op een sterk verkleind beeld. Per schaal
# een tegelmaat in pixels van het origineel; het hele beeld (op 640 verkleind) is altijd de eerste.
MATEN = (1280, 640)
OVERLAP = 0.25
# Een box die zo dicht (pixels) langs een tegelrand ligt is afgesneden; de buurtegel ziet hem heel
RAND = 10
# Twee boxen met meer overlap dan dit zijn dezelfde persoon, in twee tegels gevonden
DUBBEL = 0.5
# Cloaky gebruikt de CPU, alle Intel-GPU's (OpenVINO noemt die "GPU" of, bij meer dan één,
# "GPU.0", "GPU.1", ...) en een Intel-NPU ("NPU"); elk apparaat wordt gemeten en alleen het
# snelste (of de snelste combinatie) wordt gebruikt, dus een trage of defecte NPU doet niet mee
VERSNELLERS = ("GPU", "NPU")
AUTOMATISCH = None
# Een opstelling wordt gemeten met zoveel tegels per gelijktijdig verzoek (na een opwarmronde)
TEGELS_METING = 6
# Meer fijne tegels per beeld dan dit kost meer dan het oplevert; de rest wacht op de volgende ronde
MAX_FIJN = 3


# Eén schrijver tegelijk in opstelling.json
_BESTAND_SLOT = threading.Lock()


# Rekenprecisie van de CPU; staat ook in de sleutel van onthouden metingen, zodat een meting van
# vóór een wijziging hiervan niet meer meetelt
CPU_REKENEN = "f32"


def nieuwe_core() -> ov.Core:
    """Een OpenVINO-core met de vaste instellingen van Cloaky."""
    core = ov.Core()
    # Gecompileerde modellen (vooral voor de iGPU, dat is traag) blijven bewaard: de tweede
    # keer starten gaat veel sneller. Het bevat alleen model-code, nooit beeld.
    core.set_property({"CACHE_DIR": str(_cachemap())})
    # De CPU rekent altijd in f32. Op processors met bfloat16 of AMX kiest OpenVINO anders zelf
    # bf16-rekenwerk: minder nauwkeurig voor de lichaamspunten, en op een virtuele machine waar
    # die instructies niet echt werken (de CI-runner) stopte het programma met "illegal
    # instruction". Op een gewone pc (zoals een i5) was f32 al de keuze; de iGPU houdt f16.
    core.set_property("CPU", {"INFERENCE_PRECISION_HINT": CPU_REKENEN})
    return core


class Detector:
    def __init__(self, model: str = MODEL_SNEL, apparaat_keuze: str | None = AUTOMATISCH) -> None:
        core = nieuwe_core()
        self._profiel = PROFIELEN[model]
        # Wat dit model kan vinden, voor de analyse
        self.soorten = self._profiel.soorten
        duur, apparaten, self._wachtrij = _beste_opstelling(
            core,
            lees_model(core, model),
            model,
            self._profiel.alleen_cpu,
            apparaat_keuze,
        )
        self._wachtrij.set_callback(_klaar)
        # Doorvoer per tegel, voor het kiezen van een detectie-interval
        self.tegelduur = duur
        # Aantal tegels van het laatst ingediende beeld
        self.laatste_tegels = 0
        # Zoveel tegels worden tegelijk verwerkt; de aanroeper houdt daar rekening mee
        self.parallel = len(self._wachtrij)
        # Welke apparaten rekenen en hoe snel; de tekst voor de gebruiker wordt hieruit samengesteld
        self.gebruik: Gebruik = [
            ({a: core.get_property(a, "FULL_DEVICE_NAME") for a in apparaten}, duur)
        ]
        self.apparaat = beschrijf(self.gebruik)

    def detecteer(self, beeld: Beeld) -> list[Persoon]:
        """Alle personen in het beeld, in pixels van het originele frame."""
        return self.indienen(beeld).result()

    def indienen(
        self, beeld: Beeld, gebieden: Sequence[Box] | None = None, heel_beeld: bool = True
    ) -> Future[list[Persoon]]:
        """Zet de tegels van een beeld klaar voor het model en geeft direct een toezegging terug.

        Met `gebieden` kijkt het model alleen daar op de fijne schalen (het hele beeld op
        grove schaal altijd, tenzij `heel_beeld` uit staat); zonder gaat het over het hele beeld.
        Meerdere beelden kunnen zo tegelijk lopen; wacht het model op een vrij verzoek, dan wacht
        deze aanroep mee.
        """
        hoogte, breedte = beeld.shape[:2]
        tegels = list(
            _tegels(beeld, gebieden, heel_beeld, self._profiel.maten, self._profiel.max_fijn)
        )
        self.laatste_tegels = len(tegels)
        # Alleen de indeling per tegel blijft bewaard; de invoer wordt pas vlak voor gebruik gemaakt
        indeling: list[tuple[float, int, int]] = []
        toezegging: Future[list[Persoon]] = Future()
        if not tegels:
            toezegging.set_result([])
            return toezegging
        uitvoer: dict[int, np.ndarray] = {}
        slot = threading.Lock()

        def ontvang(index: int, uit: np.ndarray) -> None:
            """Wordt per klare tegel aangeroepen, vanuit een thread van OpenVINO."""
            with slot:
                uitvoer[index] = uit
                if len(uitvoer) < len(tegels):
                    return
            try:
                personen = []
                for index, (x, y, tegel) in enumerate(tegels):
                    schaal, dx, dy = indeling[index]
                    tb, th = tegel.shape[1], tegel.shape[0]
                    for persoon in self._profiel.decodeer(uitvoer[index], schaal, dx, dy, tb, th):
                        persoon = persoon.verschuif(x, y)
                        if not _afgesneden(persoon.box, x, y, tb, th, breedte, hoogte):
                            personen.append(persoon)
                toezegging.set_result(_ontdubbel(personen))
            except Exception as fout:
                toezegging.set_exception(fout)

        for index, (_, _, tegel) in enumerate(tegels):
            # Eén tegel tegelijk omzetten houdt het geheugen laag, ook bij 4K/8K
            canvas, schaal, dx, dy = _canvas(tegel)
            indeling.append((schaal, dx, dy))
            self._wachtrij.start_async({0: canvas[None]}, userdata=(index, ontvang))
        return toezegging


def _klaar(
    verzoek: ov.InferRequest, userdata: tuple[int, Callable[[int, np.ndarray], None]]
) -> None:
    """Callback van de wachtrij: geeft de uitvoer van één tegel door aan zijn beeld."""
    index, ontvang = userdata
    ontvang(index, np.asarray(verzoek.get_output_tensor(0).data).copy())


# Per opstelling: de apparaten (id naar volledige naam) en de seconden per tegel van het geheel
Gebruik = list[tuple[dict[str, str], float]]


def samenvoegen(*gebruiken: Gebruik) -> Gebruik:
    """Opstellingen die een apparaat delen worden één: elk fysiek apparaat komt maar één keer
    voor, met de gemiddelde duur van de opstellingen waar het in zit."""
    groepen: list[tuple[dict[str, str], list[float]]] = []
    for apparaten, duur in (rij for gebruik in gebruiken for rij in gebruik):
        gedeeld = [g for g in groepen if g[0].keys() & apparaten.keys()]
        for g in gedeeld:
            groepen.remove(g)
        groepen.append(
            (
                {**{a: n for g in gedeeld for a, n in g[0].items()}, **apparaten},
                [d for g in gedeeld for d in g[1]] + [duur],
            )
        )
    return [(apparaten, mean(duren)) for apparaten, duren in groepen]


def beschrijf(gebruik: Gebruik) -> str:
    """Eén vermelding per apparaat (of groep die samen rekent): "GPU: naam, 30 ms per tegel"."""
    return " + ".join(
        f"{' + '.join(apparaten)}: {' + '.join(apparaten.values())}, {duur * 1000:.0f} ms per tegel"
        for apparaten, duur in gebruik
    )


Opstelling = tuple[tuple[str, ...], str, dict[str, str]]


class Kwaliteit(Enum):
    """Welk model of welke modellen de analyse gebruikt."""

    SNEL = "snel"
    GEMENGD = "gemengd"
    NAUWKEURIG = "nauwkeurig"


class Gemengd:
    """Het snelle model over het hele beeld; het nauwkeurige alleen op de fijne tegels waar
    beweging of een bekende persoon is, want daar zitten de verre personen die het snelle mist.
    """

    def __init__(self, snel: Detector, nauwkeurig: Detector) -> None:
        self._snel, self._nauwkeurig = snel, nauwkeurig
        self.tegelduur = snel.tegelduur
        self.parallel = snel.parallel
        # Hetzelfde apparaat onder beide modellen wordt één vermelding, met de gemiddelde duur
        self.gebruik = samenvoegen(snel.gebruik, nauwkeurig.gebruik)
        self.apparaat = beschrijf(self.gebruik)

    @property
    def laatste_tegels(self) -> float:
        """Kosten van het laatste beeld in tegels van het snelle model."""
        zwaarder = self._nauwkeurig.tegelduur / self._snel.tegelduur
        return self._snel.laatste_tegels + zwaarder * self._nauwkeurig.laatste_tegels

    def indienen(
        self, beeld: Beeld, gebieden: Sequence[Box] | None = None
    ) -> Future[list[Persoon]]:
        # Een volledige ronde (zonder gebieden) is goedkoop genoeg voor het snelle model alleen
        if gebieden is None:
            return self._snel.indienen(beeld)
        eerste = self._snel.indienen(beeld, [])
        tweede = self._nauwkeurig.indienen(beeld, gebieden, heel_beeld=False)
        samen: Future[list[Persoon]] = Future()

        def klaar(_: Future[list[Persoon]]) -> None:
            try:
                samen.set_result(_ontdubbel(eerste.result() + tweede.result()))
            except Exception as fout:
                samen.set_exception(fout)

        eerste.add_done_callback(lambda _: tweede.add_done_callback(klaar))
        return samen


def _laad(model: str) -> Detector:
    """Eén detector per model voor de hele app: laden en meten kost seconden."""
    with _SLOTEN[model]:
        return _gecached(model, apparaat_keuze())


@cache
def _gecached(model: str, keuze: str | None) -> Detector:
    return Detector(model, keuze)


def _keuzebestand() -> Path:
    # Naast de modelcache, net als de gemeten opstelling
    return _cachemap().parent / "apparaat.txt"


def apparaat_keuze() -> str | None:
    """Het rekenapparaat dat de gebruiker vastgezet heeft (bv. "GPU.1"), of None: automatisch."""
    with suppress(OSError):
        return _keuzebestand().read_text().strip() or AUTOMATISCH
    return AUTOMATISCH


def kies_apparaat(keuze: str | None) -> None:
    """Zet het rekenapparaat vast, of terug op automatisch (None), voor de volgende detector."""
    with suppress(OSError):
        if keuze:
            _keuzebestand().parent.mkdir(parents=True, exist_ok=True)
            _keuzebestand().write_text(keuze)
        else:
            _keuzebestand().unlink(missing_ok=True)
    # Geladen modellen blijven niet staan: de volgende analyse laadt ze op het gekozen apparaat
    _gecached.cache_clear()


def _is_rekenapparaat(apparaat: str) -> bool:
    return apparaat == "CPU" or apparaat.startswith(VERSNELLERS)


def rekenapparaten() -> dict[str, str]:
    """Id en volledige naam van elk rekenapparaat dat Cloaky kan gebruiken (CPU, GPU's, NPU)."""
    core = ov.Core()
    return {
        a: core.get_property(a, "FULL_DEVICE_NAME")
        for a in core.available_devices
        if _is_rekenapparaat(a)
    }


def voorlaad() -> None:
    """Laadt en meet alle modellen alvast op de achtergrond, zodat de eerste analyse direct start.

    Fouten worden hier genegeerd: ze komen alsnog (met melding) bij de eerste analyse.
    """

    def laad() -> None:
        with suppress(Exception):
            gedeelde_detector(Kwaliteit.GEMENGD)

    threading.Thread(target=laad, daemon=True).start()


def extra_detectors(soorten: frozenset[Soort]) -> list[Detector]:
    """De extra modellen (kentekens, voertuigen) die nodig zijn om deze soorten te vinden."""
    gevraagd = soorten - {Soort.PERSOON}
    return [_laad(m) for m, profiel in PROFIELEN.items() if profiel.soorten & gevraagd]


def gedeelde_detector(kwaliteit: Kwaliteit = Kwaliteit.SNEL) -> Detector | Gemengd:
    if kwaliteit is Kwaliteit.GEMENGD:
        return Gemengd(_laad(MODEL_SNEL), _laad(MODEL_NAUWKEURIG))
    return _laad(MODEL_NAUWKEURIG if kwaliteit is Kwaliteit.NAUWKEURIG else MODEL_SNEL)


def _cachemap() -> Path:
    return datamap() / "modelcache"


def _opstellingen(core: ov.Core, alleen_cpu: bool, keuze: str | None) -> list[Opstelling]:
    """Te meten opstellingen: elk apparaat alleen (iedere GPU en de CPU), en alles samen.

    Met een vaste `keuze` blijft alleen dat apparaat over (bestaat het niet meer, dan is het
    weer automatisch).
    """
    apparaten = tuple(
        sorted(
            (
                a
                for a in core.available_devices
                if a == "CPU" or (_is_rekenapparaat(a) and not alleen_cpu)
            ),
            # GPU's voor de CPU
            key=lambda a: a == "CPU",
        )
    )
    if keuze in apparaten:
        apparaten = (keuze,)
    opstellingen: list[Opstelling] = [
        ((a,), a, {"PERFORMANCE_HINT": "THROUGHPUT"}) for a in apparaten
    ]
    if len(apparaten) > 1:
        # AUTO met deze hint verdeelt het werk over alle apparaten tegelijk
        opstellingen.append(
            (
                apparaten,
                "AUTO:" + ",".join(apparaten),
                {"PERFORMANCE_HINT": "CUMULATIVE_THROUGHPUT"},
            )
        )
    return opstellingen


def _canvas(beeld: Beeld) -> tuple[Beeld, float, int, int]:
    """Beeld op het vaste modelformaat: gecentreerd met grijze randen (letterbox).

    Geeft (canvas, schaal, dx, dy); (dx, dy) is de grijze rand links en boven.
    """
    hoogte, breedte = beeld.shape[:2]
    schaal = INVOER / max(hoogte, breedte)
    b, h = round(breedte * schaal), round(hoogte * schaal)
    canvas = np.full((INVOER, INVOER, 3), GRIJS, np.uint8)
    dx, dy = (INVOER - b) // 2, (INVOER - h) // 2
    canvas[dy : dy + h, dx : dx + b] = cv2.resize(beeld, (b, h), interpolation=cv2.INTER_AREA)
    return canvas, schaal, dx, dy


def _personen(uit: np.ndarray, schaal: float, dx: int, dy: int, b: int, h: int) -> list[Persoon]:
    """Zet de modeluitvoer (1000, 57) om naar personen in pixels van de tegel.

    Per rij: x1 y1 x2 y2 zekerheid klasse + 17 punten van (x, y, zekerheid).
    """
    personen = []
    for rij in uit[0][uit[0][:, 4] >= MIN_BOX]:
        punten = rij[6:].reshape(AANTAL_PUNTEN, 3).copy()
        zichtbaar = punten[:, 2] >= MIN_PUNT
        if zichtbaar.sum() < MIN_ZICHTBAAR:
            continue
        # Zekerheid van het model maal de gemiddelde zekerheid van de lichaamspunten: een lamp of
        # boom krijgt soms een hoge boxscore, maar zelden punten die op een lichaam lijken
        zekerheid = float(rij[4]) * float(punten[zichtbaar, 2].mean())
        punten[:, :2] = (punten[:, :2] - (dx, dy)) / schaal
        x1, y1, x2, y2 = (rij[:4] - (dx, dy, dx, dy)) / schaal
        personen.append(Persoon(Box(x1, y1, x2, y2).begrens(b, h), punten, zekerheid))
    return personen


def _voertuigen(uit: np.ndarray, schaal: float, dx: int, dy: int, b: int, h: int) -> list[Persoon]:
    """Zet de modeluitvoer (1, 1000, 6) om naar voertuigen in pixels van de tegel, als personen
    zonder lichaamspunten met hun soort.

    Per rij: x1 y1 x2 y2 zekerheid klasse (COCO); andere klassen dan fiets, auto, motor, bus en
    vrachtwagen blijven weg.
    """
    leeg = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    voertuigen = []
    for rij in uit[0][uit[0][:, 4] >= MIN_VOERTUIG]:
        if (soort := VOERTUIG_SOORTEN.get(int(rij[5]))) is None:
            continue
        x1, y1, x2, y2 = (rij[:4] - (dx, dy, dx, dy)) / schaal
        voertuigen.append(Persoon(Box(x1, y1, x2, y2).begrens(b, h), leeg, float(rij[4]), soort))
    return voertuigen


def _kentekens(uit: np.ndarray, schaal: float, dx: int, dy: int, b: int, h: int) -> list[Persoon]:
    """Zet de modeluitvoer (N, 7) om naar kentekens in pixels van de tegel, als personen zonder
    lichaamspunten.

    Per rij: batch x1 y1 x2 y2 klasse zekerheid (het model past zelf al NMS toe).
    """
    leeg = np.zeros((AANTAL_PUNTEN, 3), np.float32)
    kentekens = []
    for rij in uit[uit[:, 6] >= MIN_KENTEKEN]:
        x1, y1, x2, y2 = (rij[1:5] - (dx, dy, dx, dy)) / schaal
        kentekens.append(
            Persoon(Box(x1, y1, x2, y2).begrens(b, h), leeg, float(rij[6]), Soort.KENTEKEN)
        )
    return kentekens


@dataclass(frozen=True)
class Profiel:
    """Hoe een model gebruikt wordt: zijn uitvoer, tegelmaten en wat het kan vinden."""

    decodeer: Callable[[np.ndarray, float, int, int, int, int], list[Persoon]]
    maten: tuple[int, ...] = MATEN
    max_fijn: int = MAX_FIJN
    # Het kentekenmodel heeft een dynamische uitvoer, die op de iGPU onbetrouwbaar is
    alleen_cpu: bool = False
    soorten: frozenset[Soort] = frozenset({Soort.PERSOON})


# Kentekens en voertuigen zijn extra modellen naast dat van personen: tegels op de eigen modelmaat
# (geen verkleining), en niet meer dan twee per beeld
MATEN_EXTRA = (640,)
MAX_FIJN_EXTRA = 2
PROFIELEN = {
    MODEL_SNEL: Profiel(_personen),
    MODEL_NAUWKEURIG: Profiel(_personen),
    MODEL_KENTEKEN: Profiel(
        _kentekens, MATEN_EXTRA, MAX_FIJN_EXTRA, True, frozenset({Soort.KENTEKEN})
    ),
    MODEL_VOERTUIG: Profiel(
        _voertuigen, MATEN_EXTRA, MAX_FIJN_EXTRA, False, frozenset(VOERTUIG_SOORTEN.values())
    ),
}

# Eén slot per model: de voorlaadthread en een analyse laden nooit hetzelfde model dubbel, maar een
# al geladen model hoeft niet te wachten op een ander
_SLOTEN = {m: threading.Lock() for m in PROFIELEN}


def lees_model(core: ov.Core, naam: str) -> ov.Model:
    """Leest een model dat het 8-bit BGR-canvas (NHWC) rechtstreeks aanneemt.

    De omzetting naar RGB, 0-1 en NCHW zit in het model zelf en draait zo op het rekenapparaat
    (GPU of CPU-kernels) in plaats van in Python op de hoofdthread: dat was een tiende van de
    analysetijd op de laptop (gemeten) en het kost een vierde van het geheugen per tegel.
    """
    model = core.read_model(str(files("cloaky.modellen").joinpath(naam)))
    ppp = PrePostProcessor(model)
    invoer = ppp.input()
    invoer.tensor().set_element_type(Type.u8).set_layout(Layout("NHWC")).set_color_format(
        ColorFormat.BGR
    )
    invoer.model().set_layout(Layout("NCHW"))
    invoer.preprocess().convert_element_type(Type.f32).convert_color(ColorFormat.RGB).scale(255.0)
    return ppp.build()


def _beste_opstelling(
    core: ov.Core, model: ov.Model, naam: str, alleen_cpu: bool, keuze: str | None
) -> tuple[float, tuple[str, ...], ov.AsyncInferQueue]:
    """Kiest de snelste opstelling (elke GPU, de CPU, en alles tegelijk) en onthoudt die per pc.

    Elke opstelling wordt gemeten met meerdere tegels tegelijk; de snelste wint. Zo werkt dit op
    elke pc zonder aannames en valt het terug op de CPU. De meting kost seconden, dus het
    resultaat gaat naar de cachemap: de volgende start slaat het meten over.
    """
    # Naast (niet in) de modelcache van OpenVINO, die geen vreemde bestanden verwacht
    bestand = _cachemap().parent / "opstelling.json"
    # Een nieuwe OpenVINO-versie kan de snelheid veranderen: dan opnieuw meten
    sleutel = f"{naam}|{ov.get_version()}|{CPU_REKENEN}|" + "|".join(
        f"{a}:{core.get_property(a, 'FULL_DEVICE_NAME')}" for a in core.available_devices
    )
    bekend: dict[str, list[object]] = {}
    with suppress(OSError, ValueError):
        bekend = json.loads(bestand.read_text())
    opstellingen = _opstellingen(core, alleen_cpu, keuze)
    # Een vaste keuze wordt niet vergeleken en ook niet onthouden: dat is de keuze van de gebruiker
    vast = keuze is not None and len(opstellingen) == 1 and opstellingen[0][1] == keuze
    if vast:
        bekend = {}
    kandidaten = []
    fout: RuntimeError | None = None
    for apparaten, apparaat, opties in opstellingen:
        onthouden = bekend.get(sleutel)
        if onthouden and onthouden[0] != apparaat:
            continue
        try:
            wachtrij = _compileer(core, model, apparaat, opties)
        except RuntimeError as uitzondering:
            # Defecte of ontbrekende driver: deze opstelling valt af
            fout = uitzondering
            continue
        if onthouden:
            return float(onthouden[1]), apparaten, wachtrij  # type: ignore[arg-type]
        kandidaten.append((_meet(wachtrij), apparaten, apparaat, wachtrij))
    if not kandidaten:
        if sleutel in bekend:
            # De onthouden opstelling werkt niet meer (nieuwe driver?): opnieuw meten
            bestand.unlink(missing_ok=True)
            return _beste_opstelling(core, model, naam, alleen_cpu, keuze)
        if vast:
            # Het vastgezette apparaat werkt niet: terug naar automatisch kiezen
            return _beste_opstelling(core, model, naam, alleen_cpu, AUTOMATISCH)
        raise RuntimeError(teksten.FOUT_GEEN_CPU) from fout
    duur, apparaten, apparaat, wachtrij = min(kandidaten, key=lambda k: k[0])
    if not vast:
        _onthoud(bestand, sleutel, [apparaat, duur])
    return duur, apparaten, wachtrij


def _onthoud(bestand: Path, sleutel: str, waarde: list[object]) -> None:
    """Voegt één meting toe aan het bestand. Het bestand wordt vlak ervoor opnieuw gelezen: de
    modellen laden tegelijk en schrijven anders elkaars metingen weg."""
    with _BESTAND_SLOT, suppress(OSError):
        bekend: dict[str, list[object]] = {}
        with suppress(OSError, ValueError):
            bekend = json.loads(bestand.read_text())
        bekend[sleutel] = waarde
        bestand.parent.mkdir(parents=True, exist_ok=True)
        bestand.write_text(json.dumps(bekend))


def _compileer(
    core: ov.Core, model: ov.Model, apparaat: str, opties: dict[str, str]
) -> ov.AsyncInferQueue:
    """Compileert het model; lukt dat niet met meerdere parallelle stromen (te weinig geheugen of
    kernen), dan met de standaardinstelling van het apparaat: langzamer, maar werkend."""
    try:
        return ov.AsyncInferQueue(core.compile_model(model, apparaat, opties))
    except RuntimeError:
        if not opties:
            raise
        return ov.AsyncInferQueue(core.compile_model(model, apparaat, {}))


def _meet(wachtrij: ov.AsyncInferQueue) -> float:
    """Gemiddelde seconden per tegel bij zoveel tegels tegelijk als de opstelling aankan."""
    invoer = np.full((1, INVOER, INVOER, 3), GRIJS, np.uint8)
    aantal = len(wachtrij) * TEGELS_METING

    def ronde() -> float:
        start = perf_counter()
        for _ in range(aantal):
            wachtrij.start_async({0: invoer})
        wachtrij.wait_all()
        return perf_counter() - start

    # De eerste ronde is opwarmen; alleen de tweede telt
    ronde()
    return ronde() / aantal


def _tegels(
    beeld: Beeld,
    gebieden: Sequence[Box] | None,
    heel_beeld: bool = True,
    maten: tuple[int, ...] = MATEN,
    max_fijn: int = MAX_FIJN,
) -> Iterator[tuple[int, int, Beeld]]:
    """De tegels voor het model: het hele beeld plus de fijne tegels die `gebieden` het meest raken.

    Zonder `gebieden` volgen alle fijne tegels; met gebieden hooguit `max_fijn`, de drukste eerst.
    """
    hoogte, breedte = beeld.shape[:2]
    grootste = max(breedte, hoogte)
    if heel_beeld:
        yield 0, 0, beeld
    fijn: list[tuple[float, int, int, Beeld]] = []
    for maat in (m for m in maten if m < grootste):
        tb, th = min(maat, breedte), min(maat, hoogte)
        for x in _posities(breedte, tb):
            for y in _posities(hoogte, th):
                tegel = Box(x, y, x + tb, y + th)
                # Elk bewegend gebied telt, ook een klein ver weg (veel verschillende gebieden
                # gaan voor één groot, zoals bladeren); dekking beslist bij gelijke stand
                score = (
                    1.0
                    if gebieden is None
                    else sum(1 + g.overlap(tegel) / (tb * th) for g in gebieden if g.overlap(tegel))
                )
                if score > 0:
                    fijn.append((score, x, y, beeld[y : y + th, x : x + tb]))
    if gebieden is not None:
        fijn = sorted(fijn, key=lambda t: -t[0])[:max_fijn]
    for _, x, y, uitsnede in fijn:
        yield x, y, uitsnede


def _posities(lengte: int, tegel: int) -> list[int]:
    """Beginposities van tegels met OVERLAP die samen de hele lengte beslaan."""
    stap = tegel * (1 - OVERLAP)
    aantal = max(ceil((lengte - tegel) / stap), 0) + 1
    return [round(i * (lengte - tegel) / max(aantal - 1, 1)) for i in range(aantal)]


def _afgesneden(box: Box, x: int, y: int, tb: int, th: int, breedte: int, hoogte: int) -> bool:
    """Raakt de box een tegelrand die binnen het beeld ligt? Dan ziet de buurtegel hem heel."""
    return (
        (x > 0 and box.x1 <= x + RAND)
        or (y > 0 and box.y1 <= y + RAND)
        or (x + tb < breedte and box.x2 >= x + tb - RAND)
        or (y + th < hoogte and box.y2 >= y + th - RAND)
    )


def _ontdubbel(personen: list[Persoon]) -> list[Persoon]:
    """Houdt van overlappende boxen van dezelfde soort de zekerste."""
    behouden: list[Persoon] = []
    for persoon in sorted(personen, key=lambda p: -p.zekerheid):
        if all(persoon.soort is not p.soort or persoon.box.iou(p.box) < DUBBEL for p in behouden):
            behouden.append(persoon)
    return behouden
