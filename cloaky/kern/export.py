"""Geblurde video wegschrijven met een hardware- of software-H.264-encoder."""

from fractions import Fraction
from pathlib import Path
from typing import cast

import av
from av.video.stream import VideoStream

from cloaky import teksten
from cloaky.kern.analyse import Analyse, Voortgang
from cloaky.kern.blur import Modus, blur_frame
from cloaky.kern.bron import Videobron

# Op volgorde van voorkeur, met de kwaliteitsinstelling per encoder: Intel QSV (iGPU) is het
# snelst; libx264 en mpeg4 werken overal
ENCODERS: tuple[tuple[str, dict[str, str]], ...] = (
    ("h264_qsv", {"global_quality": "23"}),
    ("libx264", {"crf": "20", "preset": "veryfast"}),
    ("mpeg4", {"qscale": "3"}),
)


def exporteer(
    pad_in: Path,
    pad_uit: Path,
    analyse: Analyse,
    geselecteerd: set[int],
    modus: Modus,
    voortgang: Voortgang,
) -> str | None:
    """Schrijft de video met de geselecteerde personen geblurd; geeft de gebruikte encoder terug.

    Bij annuleren wordt het onvolledige bestand verwijderd en is het resultaat None.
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
