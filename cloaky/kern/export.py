"""Geblurde video wegschrijven met een hardware- of software-H.264-encoder."""

import shutil
from collections.abc import Iterator
from contextlib import AbstractContextManager
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple, cast

import av
from av.audio.stream import AudioStream
from av.video.codeccontext import VideoCodecContext
from av.video.frame import PictureType
from av.video.stream import VideoStream

from cloaky import teksten
from cloaky.kern.analyse import Analyse, Voortgang
from cloaky.kern.blur import Blurkeuze, blur_frame
from cloaky.kern.bron import Beeld, Videobron
from cloaky.kern.draad import vooruit_lezen
from cloaky.kern.hardware import frames_in_budget
from cloaky.kern.sense import (
    Camera,
    FragmentSchrijver,
    SenseBron,
    export_wortel,
    lees_fragment,
    pas_blokken_aan,
)


class Encoder(NamedTuple):
    naam: str
    opties: dict[str, str]
    # De hardware-encoders van Intel (QSV) openen alleen met nv12 (gemeten: met yuv420p valt QSV
    # stil af en gaat de export op de CPU); de andere nemen yuv420p
    formaat: str = "yuv420p"


VIDEOTOOLBOX = {"flags": "+qscale", "global_quality": str(65 * 118)}  # 118 = FF_QP2LAMBDA

# Op volgorde van voorkeur, met de kwaliteitsinstelling per encoder: de hardware-encoders van de
# GPU (Intel QSV, Nvidia NVENC, AMD AMF, Apple VideoToolbox) zijn het snelst, en een encoder zonder
# passende hardware valt bij het openen af; libx264 en mpeg4 werken overal
ENCODERS: tuple[Encoder, ...] = (
    Encoder("h264_qsv", {"global_quality": "23"}, "nv12"),
    Encoder("h264_nvenc", {"rc": "vbr", "cq": "23"}),
    Encoder("h264_amf", {"rc": "cqp", "qp_i": "23", "qp_p": "23"}),
    # Apple (VideoToolbox, ook in de Apple-chip): kwaliteit 0-100, hoger is beter
    Encoder("h264_videotoolbox", VIDEOTOOLBOX),
    Encoder("libx264", {"crf": "20", "preset": "veryfast"}),
    Encoder("mpeg4", {"qscale": "3"}),
)

# Boven 4K kunnen de H.264-hardware-encoders niet meer (AVC-limiet): dan eerst HEVC proberen
ENCODERS_8K: tuple[Encoder, ...] = (
    Encoder("hevc_qsv", {"global_quality": "23"}, "nv12"),
    Encoder("hevc_nvenc", {"rc": "vbr", "cq": "23"}),
    Encoder("hevc_amf", {"rc": "cqp", "qp_i": "23", "qp_p": "23"}),
    Encoder("hevc_videotoolbox", VIDEOTOOLBOX),
)
# Vanaf zoveel pixels per beeld
GROOT_BEELD = 4096 * 2304

# Zoveel geblurde frames staan hooguit klaar voor de encoder (yuv420p: bij 8K ruim 50 MB per
# frame); bij weinig geheugen minder, tot 1/DEEL_KLAAR van het geheugen
KLAAR = 3
DEEL_KLAAR = 20
# libx264 kijkt zoveel frames vooruit (zijn eigen standaard); elk frame kost hem bij 8K ruim 100 MB
# (gemeten: 2,5 GB bij 10, 2,0 GB bij 5), dus bij weinig geheugen kijkt hij minder ver, tot
# 1/DEEL_ENCODER van het geheugen. De kwaliteit (crf) blijft gelijk.
VOORUIT_ENCODER = 10
DEEL_ENCODER = 8

SENSE_ENCODER = "libx264"
SENSE_OPTIES = {
    "preset": "veryfast",
    "crf": "20",
    "profile": "main",
    "x264-params": "bframes=0:scenecut=0:keyint=infinite:forced-idr=1:repeat-headers=1",
}


def exporteer(
    pad_in: Path,
    pad_uit: Path,
    analyse: Analyse,
    keuze: Blurkeuze,
    voortgang: Voortgang,
) -> str | None:
    """Schrijft de video geblurd volgens de keuze; geeft de gebruikte encoder terug.

    Bij annuleren wordt het onvolledige bestand verwijderd en is de uitkomst None.
    """
    # Schrijven naar het bronbestand (ook via een hardlink) wist het origineel voor het gelezen is
    if pad_uit.exists() and pad_uit.samefile(pad_in):
        raise ValueError(teksten.FOUT_EXPORT_ZELFDE)
    with Videobron(pad_in) as bron:
        # Even afmetingen zijn voor yuv420p verplicht; een oneven laatste rij/kolom vervalt
        breedte, hoogte = bron.breedte // 2 * 2, bron.hoogte // 2 * 2
        rate = Fraction(bron.fps).limit_denominator(1000)
        uit, stroom, encoder = _open_uitvoer(pad_uit, breedte, hoogte, rate)
        formaat = stroom.codec_context.pix_fmt or "yuv420p"
        geluid = _geluidsstroom(pad_in, uit)
        afgebroken = False
        try:
            # Drie stappen op eigen threads: decoderen, blurren en (hier) coderen en wegschrijven
            with (
                bron.vooruit() as frames,
                _geblurd(frames, analyse, keuze, breedte, hoogte, formaat) as klaar,
            ):
                for teller, (nummer, frame) in enumerate(klaar):
                    frame.pts = teller
                    uit.mux(stroom.encode(frame))
                    if not voortgang(nummer + 1, bron.aantal):
                        afgebroken = True
                        break
            if not afgebroken:
                # Leegmaken van de encoder: de laatste frames zitten nog in de wachtrij
                uit.mux(stroom.encode())
                if geluid:
                    _kopieer_geluid(pad_in, uit, geluid)
        finally:
            uit.close()
    if afgebroken:
        pad_uit.unlink()
        return None
    return encoder


def _geblurd(
    frames: Iterator[tuple[int, Beeld]],
    analyse: Analyse,
    keuze: Blurkeuze,
    breedte: int,
    hoogte: int,
    formaat: str = "yuv420p",
) -> AbstractContextManager[Iterator[tuple[int, av.VideoFrame]]]:
    """De frames geblurd en omgezet naar het pixelformaat van de encoder, op een eigen thread: de
    omzetting hoort bij het blurren, zodat de encoder alleen nog hoeft te coderen."""

    def blur() -> Iterator[tuple[int, av.VideoFrame]]:
        for nummer, beeld in frames:
            geblurd = blur_frame(beeld, analyse.per_frame.get(nummer, {}), keuze, nummer)
            frame = av.VideoFrame.from_ndarray(geblurd[:hoogte, :breedte], format="bgr24")
            yield nummer, frame.reformat(format=formaat)

    diepte = frames_in_budget(breedte * hoogte * 3 // 2, DEEL_KLAAR, 1, KLAAR)
    return vooruit_lezen(blur(), diepte)


def _geluidsstroom(pad_in: Path, uit: av.container.OutputContainer) -> AudioStream | None:
    """Een geluidsstroom in de uitvoer naar het voorbeeld van de bron, of None zonder geluid
    (of als de uitvoer die codec niet aankan: dan gaat de video toch zonder geluid door)."""
    with av.open(str(pad_in)) as bron:
        if not bron.streams.audio:
            return None
        try:
            return uit.add_stream_from_template(bron.streams.audio[0])
        except (av.error.FFmpegError, ValueError):
            return None


def _kopieer_geluid(pad_in: Path, uit: av.container.OutputContainer, stroom: AudioStream) -> None:
    """Zet het geluid ongewijzigd (zonder opnieuw te coderen) over: de pakketten van de bron."""
    with av.open(str(pad_in)) as bron:
        for pakket in bron.demux(bron.streams.audio[0]):
            # Het laatste, lege pakket van de demuxer heeft geen tijdstempel
            if pakket.dts is not None:
                pakket.stream = stroom
                uit.mux(pakket)


def _open_uitvoer(
    pad: Path, breedte: int, hoogte: int, rate: Fraction
) -> tuple[av.container.OutputContainer, VideoStream, str]:
    """Opent de eerste encoder uit ENCODERS die op deze pc werkt."""
    for naam, opties, formaat in (ENCODERS_8K if breedte * hoogte > GROOT_BEELD else ()) + ENCODERS:
        uit = av.open(str(pad), "w")
        try:
            if naam == "libx264":
                kijk = frames_in_budget(breedte * hoogte * 3, DEEL_ENCODER, 2, VOORUIT_ENCODER)
                opties = {**opties, "rc-lookahead": str(kijk)}
            stroom = cast(VideoStream, uit.add_stream(naam, rate=rate, options=opties))
            stroom.width, stroom.height, stroom.pix_fmt = breedte, hoogte, formaat
            stroom.codec_context.open()
        except (av.error.FFmpegError, ValueError):
            # Encoder ontbreekt of de hardware ontbreekt: volgende proberen
            uit.close()
            continue
        return uit, stroom, naam
    raise RuntimeError(teksten.FOUT_GEEN_ENCODER)


class SenseTaak(NamedTuple):
    """Eén camera van een Sense-export die geblurd moet worden."""

    camera_map: Path
    analyse: Analyse
    keuze: Blurkeuze


def exporteer_sense(taken: list[SenseTaak], uit: Path, voortgang: Voortgang) -> str | None:
    """Schrijft een complete nieuwe Sense-export in `uit`: de camera's in `taken` met geblurde
    beelden, al het andere (ook andere camera's en de SensePlayer) ongewijzigd meegekopieerd.

    Bij annuleren wordt de nieuwe map verwijderd en is de uitkomst None.
    """
    wortel = export_wortel(taken[0].camera_map)
    if uit.exists() or uit.resolve().is_relative_to(wortel.resolve()):
        raise ValueError(teksten.FOUT_EXPORT_BESTAAT)
    brons = [SenseBron(Camera.van_map(taak.camera_map)) for taak in taken]
    vervangen = {
        p.resolve()
        for bron in brons
        for f in bron.camera.fragmenten
        for p in (f, f.with_name(f.name.replace(".data", ".index")))
    }
    shutil.copytree(
        wortel,
        uit,
        ignore=lambda submap, namen: [
            n for n in namen if (Path(submap) / n).resolve() in vervangen
        ],
    )
    totaal, gedaan = sum(bron.aantal for bron in brons), 0
    try:
        for taak, bron in zip(taken, brons, strict=True):
            nieuw = uit / taak.camera_map.relative_to(wortel)
            hoogte, breedte = bron.hoogte // 2 * 2, bron.breedte // 2 * 2
            with (
                bron,
                bron.vooruit() as frames,
                _geblurd(frames, taak.analyse, taak.keuze, breedte, hoogte) as geblurd,
            ):
                klaar = _schrijf_camera(bron, geblurd, nieuw, deel(voortgang, gedaan, totaal))
            if not klaar:
                shutil.rmtree(uit)
                return None
            gedaan += bron.aantal
    except BaseException:
        shutil.rmtree(uit, ignore_errors=True)
        raise
    return SENSE_ENCODER


def deel(voortgang: Voortgang, begin: int, totaal: int) -> Voortgang:
    """Voortgang van één camera, opgeteld bij wat de eerdere camera's al klaar hadden."""
    return lambda gedaan, _: voortgang(begin + gedaan, totaal)


def _schrijf_camera(
    bron: SenseBron,
    frames: Iterator[tuple[int, av.VideoFrame]],
    nieuw: Path,
    voortgang: Voortgang,
) -> bool:
    """Schrijft de geblurde frames per fragment; False als de gebruiker annuleert."""
    groottes: dict[str, int] = {}
    fragmenten = [lees_fragment(f) for f in bron.camera.fragmenten]
    fragment = -1
    schrijver: FragmentSchrijver | None = None
    encoder: VideoCodecContext | None = None
    try:
        for nummer, frame in frames:
            # Een nieuw fragment krijgt zijn eigen bestand en encoder: het begint met een
            # sleutelframe
            if fragment < 0 or nummer >= bron.begin[fragment + 1]:
                if schrijver and encoder:
                    _leeg(encoder, schrijver)
                    schrijver.sluit()
                fragment += 1
                kop, opnamen = fragmenten[fragment]
                pad = nieuw / bron.camera.fragmenten[fragment].relative_to(bron.camera.map)
                pad.parent.mkdir(parents=True, exist_ok=True)
                schrijver = FragmentSchrijver(pad, kop, opnamen)
                encoder = _sense_encoder(bron)
                groottes[pad.parent.name + "/" + pad.name.removesuffix(".Video.data")] = 0
            assert schrijver and encoder
            frame.pts = nummer - bron.begin[fragment]
            # Sleutelframes staan vast in de kop van elk record: de encoder volgt het origineel
            if fragmenten[fragment][1][nummer - bron.begin[fragment]].sleutel:
                frame.pict_type = PictureType.I
            for pakket in encoder.encode(frame):
                schrijver.schrijf(bytes(pakket), pakket.is_keyframe)
            if not voortgang(nummer + 1, bron.aantal):
                schrijver.afbreken()
                return False
        assert schrijver and encoder
        _leeg(encoder, schrijver)
        schrijver.sluit()
    except BaseException:
        if schrijver:
            schrijver.afbreken()
        raise
    for naam in groottes:
        groottes[naam] = (nieuw / (naam + ".Video.data")).stat().st_size
    pas_blokken_aan(nieuw / "blocks.index", groottes)
    return True


def _leeg(encoder: VideoCodecContext, schrijver: FragmentSchrijver) -> None:
    for pakket in encoder.encode(None):
        schrijver.schrijf(bytes(pakket), pakket.is_keyframe)


def _sense_encoder(bron: SenseBron) -> VideoCodecContext:
    """H.264 zoals de Sense-recorder: geen B-frames, parameter-sets bij elk sleutelframe."""
    context = av.CodecContext.create("libx264", "w")
    context.width, context.height = bron.breedte // 2 * 2, bron.hoogte // 2 * 2
    context.pix_fmt = "yuv420p"
    context.framerate = Fraction(bron.fps).limit_denominator(1000)
    context.time_base = 1 / context.framerate
    context.options = dict(SENSE_OPTIES)
    context.open()
    return context
