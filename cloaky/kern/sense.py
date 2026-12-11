"""Sense-exports (TKH/VDG): de DIVA-opnamebestanden lezen en geblurd weer terugschrijven.

Een export is een map met `Program\\` (SensePlayer) en `Data\\Export_*\\Store\\DivaStore_NNN\\`: één
map per camera, met per fragment `<datum>\\DVR<tijd>.Video.data` en `.Video.index`. Een `.data`
bestand is een DIVA v2-container met H.264 (Annex-B), één record per frame:

    kop      b"DIVA", u32 versie (2), f64 starttijd (OLE-datum)           16 bytes
    record 1 u32 lengte, daarna `lengte` bytes: sleutelkop + beeld
    record n f64 tijd, u32 lengte, daarna `lengte` bytes: kop + beeld
    kop      u32 vlag (0x80007 sleutelframe, 8 gewoon), f64 tijd van het vorige sleutelframe,
             u32 (2 bij een sleutelframe, anders 0), en alleen bij een sleutelframe nog een u32
             met de lengte van de SPS; het beeld (Annex-B) volgt. Een sleutelframe bevat zelf
             SPS en PPS, zodat elk sleutelframe een los beginpunt is.

`.index` bevat (u32 8, u32 0, u32 lengte van record 1) en per verder record (f64 tijd, u32 plek,
u32 0, u32 lengte). `blocks.index` van de camera somt de fragmenten op.
"""

import re
import struct
from bisect import bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from math import ceil
from pathlib import Path
from statistics import median
from typing import NamedTuple

import av
from av.video.codeccontext import VideoCodecContext

from cloaky import teksten
from cloaky.kern.bron import Beeld, Bron, Videobron, naar_beeld

KOP = struct.Struct("<4sId")
SLEUTEL, GEWOON = 0x80007, 8
RECORD = struct.Struct("<dIIdI")
VERSIE = 2
STARTCODE = re.compile(rb"\x00\x00\x01")


class Opname(NamedTuple):
    """Eén frame in een fragment: waar het staat en wat de kop zegt."""

    plek: int
    tijd: float
    lengte: int
    sleutel: bool
    vorig_sleutel: float
    extra: int


@dataclass(frozen=True)
class Camera:
    map: Path
    fragmenten: tuple[Path, ...]

    @classmethod
    def van_map(cls, pad: Path) -> "Camera":
        return cls(pad, tuple(sorted(pad.glob("*/*.Video.data"))))

    @property
    def naam(self) -> str:
        return camera_naam(self.map)


def camera_naam(camera_map: Path) -> str:
    return str(teksten.SENSE_CAMERA.format(nr=int(camera_map.name.rsplit("_", 1)[-1])))


def vind_cameras(pad: Path) -> list[Camera]:
    """Alle camera's in een export (of in een map daarbinnen), op volgorde van nummer."""
    cameras = (Camera.van_map(m) for m in sorted(pad.rglob("DivaStore_*")) if m.is_dir())
    return [camera for camera in cameras if camera.fragmenten]


def export_wortel(camera_map: Path) -> Path:
    """De map met Program en Data: drie niveaus boven de camera (Data/Export_x/Store/Divastore)."""
    return camera_map.parents[3]


def lees_fragment(pad: Path) -> tuple[bytes, list[Opname]]:
    """Kop van het bestand en alle frames, via de kop van elk record (de beelden blijven staan)."""
    grootte = pad.stat().st_size
    with pad.open("rb") as f:
        kop = f.read(KOP.size)
        if KOP.unpack(kop)[:2] != (b"DIVA", VERSIE):
            raise ValueError(teksten.FOUT_SENSE_FORMAAT.format(naam=pad.name))
        lengte = struct.unpack("<I", f.read(4))[0]
        vlag, tijd, _, extra = struct.unpack("<IdII", f.read(20))
        opnamen = [Opname(KOP.size, tijd, lengte, True, tijd, extra)]
        plek = KOP.size + 4 + lengte
        while plek + RECORD.size <= grootte:
            f.seek(plek)
            tijd, lengte, vlag, vorig, extra = RECORD.unpack(f.read(RECORD.size))
            opnamen.append(Opname(plek, tijd, lengte, vlag != GEWOON, vorig, extra))
            plek += 12 + lengte
    if plek != grootte:
        raise ValueError(teksten.FOUT_SENSE_FORMAAT.format(naam=pad.name))
    return kop, opnamen


def _beeld_plek(opname: Opname) -> tuple[int, int]:
    """(begin, lengte) van het H.264-beeld zelf; sleutelframes hebben vier bytes extra kop."""
    if opname.plek == KOP.size:
        return opname.plek + 4 + 20, opname.lengte - 20
    kop = 12 + 16 + (4 if opname.sleutel else 0)
    return opname.plek + kop, opname.lengte - (kop - 12)


class SenseBron(Bron):
    """Alle fragmenten van één camera achter elkaar als één video."""

    def __init__(self, camera: Camera) -> None:
        self.camera = camera
        self._fragmenten = [lees_fragment(p)[1] for p in camera.fragmenten]
        # Eerste frame van elk fragment in de doorlopende nummering
        self.begin = [0]
        for opnamen in self._fragmenten:
            self.begin.append(self.begin[-1] + len(opnamen))
        self.aantal = self.begin[-1]
        # Tijden zijn OLE-datums (dagen); de mediane stap geeft de beeldsnelheid
        stappen = [
            (b - a) * 86400
            for opnamen in self._fragmenten
            for a, b in pairwise(o.tijd for o in opnamen)
            if b > a
        ]
        self.fps = round(1 / median(stappen), 2)
        self.breedte, self.hoogte = self._afmetingen()

    def _afmetingen(self) -> tuple[int, int]:
        for frame in self._decodeer(0, 0, 1, threads=1):
            return frame.width, frame.height
        raise ValueError(teksten.FOUT_SENSE_FORMAAT.format(naam=self.camera.map.name))

    def sluit(self) -> None:
        pass

    def _decodeer(
        self, fragment: int, eerste: int, aantal: int | None = None, threads: int = 0
    ) -> Iterator[av.VideoFrame]:
        """Decodeert de records van een fragment vanaf `eerste` (een sleutelframe).

        Bij elk sleutelframe begint een nieuwe decoder: de recorder laat tussen twee groepen
        soms tijd weg (de camera nam even niet op) waarna de framenummers van de H.264-stroom
        niet meer aansluiten, en FFmpeg slaat dan stilzwijgend de hele groep over.
        """
        einde = None if aantal is None else eerste + aantal
        context = None
        with self.camera.fragmenten[fragment].open("rb") as f:
            for opname in self._fragmenten[fragment][eerste:einde]:
                if opname.sleutel:
                    if context:
                        yield from context.decode(None)
                    context = _decoder(threads)
                begin, lengte = _beeld_plek(opname)
                f.seek(begin)
                assert context
                yield from context.decode(av.Packet(f.read(lengte)))
        if context:
            yield from context.decode(None)

    def frames(self, start: int = 0, stap: int = 1) -> Iterator[tuple[int, Beeld]]:
        """Levert (nummer, beeld) vanaf `start`; begint bij het sleutelframe ervoor."""
        if not 0 <= start < self.aantal:
            return
        fragment = bisect_right(self.begin, start) - 1
        lokaal = start - self.begin[fragment]
        eerste = max(i for i, o in enumerate(self._fragmenten[fragment][: lokaal + 1]) if o.sleutel)
        overgeslagen: tuple[int, av.VideoFrame] | None = None
        for nr in range(fragment, len(self._fragmenten)):
            # Elk fragment krijgt een eigen decoder: het begint met een sleutelframe en de
            # framenummers van de H.264-stroom lopen tussen fragmenten niet door
            nummer = self.begin[nr] + (eerste if nr == fragment else 0)
            for frame in self._decodeer(nr, eerste if nr == fragment else 0):
                if nummer >= start and (nummer - start) % stap == 0:
                    overgeslagen = None
                    yield nummer, naar_beeld(frame)
                elif nummer >= start:
                    overgeslagen = nummer, frame
                nummer += 1
        # Het laatste frame komt altijd mee, ook als het niet op de stap valt
        if overgeslagen:
            yield overgeslagen[0], naar_beeld(overgeslagen[1])


def _decoder(threads: int = 0) -> VideoCodecContext:
    context = av.CodecContext.create("h264", "r")
    context.thread_count = threads
    return context


def open_bron(pad: Path) -> Bron:
    """Een videobestand, of een camera-map uit een Sense-export, als bron."""
    if pad.is_dir():
        return SenseBron(Camera.van_map(pad))
    return Videobron(pad)


def _kop_en_sps(beeld: bytes) -> tuple[bytes, int]:
    """Zet de parameter-sets van een sleutelframe in de vorm van de Sense-recorder.

    Die schrijft vier nulbytes na de SPS en een PPS met een startcode van drie bytes; in de kop
    staat de lengte van de SPS min de laatste byte (het eindbit). Geeft (beeld, lengte).
    """
    sps, pps = [m.start() for m in STARTCODE.finditer(beeld[:200])][:2]
    # Een startcode van 4 bytes heeft een nul vóór de 3 bytes die de zoekopdracht vindt
    sps_begin = sps - 1 if sps and beeld[sps - 1] == 0 else sps
    pps_begin = pps - 1 if beeld[pps - 1] == 0 else pps
    # De PPS krijgt een startcode van 3 bytes met vier nullen ervoor (de nul van de 4 gaat eraf)
    return beeld[:pps_begin] + b"\0\0\0\0" + beeld[pps_begin + 1 :], pps_begin - sps_begin - 1


class FragmentSchrijver:
    """Schrijft de frames van één fragment als DIVA-bestand met bijbehorend .index.

    Tijden en kopvelden komen van de opnamen van het origineel; alleen de beelden zijn nieuw.
    """

    def __init__(self, pad: Path, kop: bytes, opnamen: list[Opname]) -> None:
        self._pad, self._opnamen = pad, opnamen
        self._uit = pad.open("wb")
        self._uit.write(kop)
        # (tijd, plek, lengte) per record vanaf het tweede, voor het .index
        self._index: list[tuple[float, int, int]] = []
        self._eerste = 0
        self._teller = 0

    def schrijf(self, beeld: bytes, sleutel: bool) -> None:
        """Het volgende frame, als H.264 (Annex-B)."""
        opname = self._opnamen[self._teller]
        sps = 0
        if sleutel:
            beeld, sps = _kop_en_sps(beeld)
        vorig = opname.tijd if self._teller == 0 else opname.vorig_sleutel
        body = struct.pack("<IdI", SLEUTEL if sleutel else GEWOON, vorig, 2 if sleutel else 0)
        body += (struct.pack("<I", sps) if sleutel else b"") + beeld
        plek = self._uit.tell()
        if self._teller == 0:
            self._eerste = len(body)
            self._uit.write(struct.pack("<I", len(body)))
        else:
            self._index.append((opname.tijd, plek, len(body)))
            self._uit.write(struct.pack("<dI", opname.tijd, len(body)))
        self._uit.write(body)
        self._teller += 1

    def afbreken(self) -> None:
        self._uit.close()

    def sluit(self) -> None:
        """Sluit het bestand en schrijft het .index; elk frame van het origineel moet er zijn."""
        self._uit.close()
        if self._teller != len(self._opnamen):
            raise RuntimeError(teksten.FOUT_EXPORT_AANTAL)
        index = bytearray(self._pad.read_bytes()[: KOP.size])
        index += struct.pack("<III", 8, 0, self._eerste)
        for tijd, plek, lengte in self._index:
            index += struct.pack("<dIII", tijd, plek, 0, lengte)
        self._pad.with_name(self._pad.name.replace(".data", ".index")).write_bytes(index)


# Eén regel in blocks.index: naam (32), starttijd, twee u64 (waarvan de tweede de gereserveerde
# ruimte in bytes is, een veelvoud van 64 KiB) en vier bytes vulling
BLOK = struct.Struct("<32sdQQ4x")
BLOK_RASTER = 65536


def pas_blokken_aan(pad: Path, groottes: dict[str, int]) -> None:
    """Zorgt dat blocks.index per fragment genoeg ruimte noemt voor het nieuwe bestand.

    `groottes` geeft per fragmentnaam (`datum/DVR…`, zonder extensie) de nieuwe grootte in bytes.
    """
    data = bytearray(pad.read_bytes())
    for plek in range(4, len(data) - BLOK.size + 1, BLOK.size):
        naam, tijd, nul, ruimte = BLOK.unpack_from(data, plek)
        nodig = ceil(groottes.get(naam.rstrip(b"\0").decode(), 0) / BLOK_RASTER) * BLOK_RASTER
        BLOK.pack_into(data, plek, naam, tijd, nul, max(ruimte, nodig))
    pad.write_bytes(data)
