"""Geblurde video wegschrijven met een hardware- of software-H.264-encoder."""

import shutil
from collections.abc import Iterator
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple, cast

import av
from av.video.codeccontext import VideoCodecContext
from av.video.frame import PictureType
from av.video.stream import VideoStream

from cloaky import teksten
from cloaky.kern.analyse import Analyse, Voortgang
from cloaky.kern.blur import Modus, blur_frame
from cloaky.kern.bron import Beeld, Videobron
from cloaky.kern.sense import (
    Camera,
    FragmentSchrijver,
    SenseBron,
    export_wortel,
    lees_fragment,
    pas_blokken_aan,
)

# Op volgorde van voorkeur, met de kwaliteitsinstelling per encoder: Intel QSV (iGPU) is het
# snelst; libx264 en mpeg4 werken overal
ENCODERS: tuple[tuple[str, dict[str, str]], ...] = (
    ("h264_qsv", {"global_quality": "23"}),
    ("libx264", {"crf": "20", "preset": "veryfast"}),
    ("mpeg4", {"qscale": "3"}),
)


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
    geselecteerd: set[int],
    modus: Modus,
    voortgang: Voortgang,
) -> str | None:
    """Schrijft de video met de geselecteerde personen geblurd; geeft de gebruikte encoder terug.

    Bij annuleren wordt het onvolledige bestand verwijderd en is de uitkomst None.
    """
    # Schrijven naar het bronbestand (ook via een hardlink) wist het origineel voor het gelezen is
    if pad_uit.exists() and pad_uit.samefile(pad_in):
        raise ValueError(teksten.FOUT_EXPORT_ZELFDE)
    with Videobron(pad_in) as bron, bron.vooruit() as frames:
        # Even afmetingen zijn voor yuv420p verplicht; een oneven laatste rij/kolom vervalt
        breedte, hoogte = bron.breedte // 2 * 2, bron.hoogte // 2 * 2
        rate = Fraction(bron.fps).limit_denominator(1000)
        uit, stroom, encoder = _open_uitvoer(pad_uit, breedte, hoogte, rate)
        afgebroken = False
        try:
            for teller, (nummer, beeld) in enumerate(frames):
                personen = [
                    p for i, p in analyse.per_frame.get(nummer, {}).items() if i in geselecteerd
                ]
                frame = av.VideoFrame.from_ndarray(
                    blur_frame(beeld, personen, modus)[:hoogte, :breedte], format="bgr24"
                )
                frame.pts = teller
                uit.mux(stroom.encode(frame))
                if not voortgang(nummer + 1, bron.aantal):
                    afgebroken = True
                    break
            if not afgebroken:
                # Leegmaken van de encoder: de laatste frames zitten nog in de wachtrij
                uit.mux(stroom.encode())
        finally:
            uit.close()
    if afgebroken:
        pad_uit.unlink()
        return None
    return encoder


def _open_uitvoer(
    pad: Path, breedte: int, hoogte: int, rate: Fraction
) -> tuple[av.container.OutputContainer, VideoStream, str]:
    """Opent de eerste encoder uit ENCODERS die op deze pc werkt."""
    for naam, opties in ENCODERS:
        uit = av.open(str(pad), "w")
        try:
            stroom = cast(VideoStream, uit.add_stream(naam, rate=rate, options=opties))
            stroom.width, stroom.height, stroom.pix_fmt = breedte, hoogte, "yuv420p"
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
    geselecteerd: set[int]


def exporteer_sense(
    taken: list[SenseTaak], uit: Path, modus: Modus, voortgang: Voortgang
) -> str | None:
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
        ignore=lambda map, namen: [n for n in namen if (Path(map) / n).resolve() in vervangen],
    )
    totaal, gedaan = sum(bron.aantal for bron in brons), 0
    try:
        for taak, bron in zip(taken, brons, strict=True):
            nieuw = uit / taak.camera_map.relative_to(wortel)
            with bron, bron.vooruit() as frames:
                klaar = _schrijf_camera(
                    bron, frames, nieuw, taak, modus, _deel(voortgang, gedaan, totaal)
                )
            if not klaar:
                shutil.rmtree(uit)
                return None
            gedaan += bron.aantal
    except BaseException:
        shutil.rmtree(uit, ignore_errors=True)
        raise
    return SENSE_ENCODER


def _deel(voortgang: Voortgang, begin: int, totaal: int) -> Voortgang:
    """Voortgang van één camera, opgeteld bij wat de eerdere camera's al klaar hadden."""
    return lambda gedaan, _: voortgang(begin + gedaan, totaal)


def _schrijf_camera(
    bron: SenseBron,
    frames: Iterator[tuple[int, Beeld]],
    nieuw: Path,
    taak: SenseTaak,
    modus: Modus,
    voortgang: Voortgang,
) -> bool:
    """Blurt alle frames en schrijft ze per fragment; False als de gebruiker annuleert."""
    groottes: dict[str, int] = {}
    fragmenten = [lees_fragment(f) for f in bron.camera.fragmenten]
    fragment = -1
    schrijver: FragmentSchrijver | None = None
    encoder: VideoCodecContext | None = None
    try:
        for nummer, beeld in frames:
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
            personen = [
                p
                for i, p in taak.analyse.per_frame.get(nummer, {}).items()
                if i in taak.geselecteerd
            ]
            frame = av.VideoFrame.from_ndarray(
                blur_frame(beeld, personen, modus)[: bron.hoogte // 2 * 2, : bron.breedte // 2 * 2],
                format="bgr24",
            )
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
    context.options = SENSE_OPTIES
    context.open()
    return context
