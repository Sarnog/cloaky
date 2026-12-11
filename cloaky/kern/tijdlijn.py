"""Tijdlijn: per persoon, kenteken of voertuig de stukken video waarin het in beeld is."""

from cloaky.kern.typen import PersonenPerFrame

# Een gat van zoveel frames of minder telt niet als weg (een gemiste detectie)
RUIMTE = 1

Stuk = tuple[int, int]


def segmenten(per_frame: PersonenPerFrame, ruimte: int = RUIMTE) -> dict[int, list[Stuk]]:
    """Per id de aaneengesloten stukken (eerste, laatste frame) waarin het voorkomt."""
    klaar: dict[int, list[Stuk]] = {}
    open_: dict[int, Stuk] = {}
    for frame, personen in sorted(per_frame.items()):
        for i in personen:
            begin, laatste = open_.get(i, (frame, frame))
            if frame - laatste > ruimte + 1:
                klaar.setdefault(i, []).append((begin, laatste))
                begin = frame
            open_[i] = (begin, frame)
    for i, stuk in open_.items():
        klaar.setdefault(i, []).append(stuk)
    return klaar
