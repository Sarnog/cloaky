"""De geopende video van de webversie: het werk eraan, de blurkeuze en de voorvertoning."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from cloaky.kern import geheugen
from cloaky.kern.analyse import LEGE_ANALYSE, Analyse
from cloaky.kern.blur import Blurkeuze, Modus, Sterkte, blur_frame
from cloaky.kern.project import Project, Werk, masker_naar_json, masker_uit_json
from cloaky.kern.typen import Soort, soort_van, volgnummer
from cloaky.web.beeldlezer import Beeldlezer, als_jpeg

# Hoe elke algemene instelling uit JSON gelezen wordt
_ALGEMEEN: dict[str, Callable[[Any], Any]] = {
    "standaard": Modus,
    "achtergrond": bool,
    "sterkte": lambda naam: Sterkte[naam],
    "soorten": lambda namen: frozenset({Soort.PERSOON, *(Soort[n] for n in namen)}),
}


def _wijzig[T](
    huidig: dict[int, T], wijzigingen: dict[str, Any], lees: Callable[[Any], T]
) -> dict[int, T]:
    """Een kopie van `huidig` met de wijzigingen (id naar waarde); een lege waarde wist het item."""
    nieuw = dict(huidig)
    for i, waarde in wijzigingen.items():
        if waarde := lees(waarde) if waarde else None:
            nieuw[int(i)] = waarde
        else:
            nieuw.pop(int(i), None)
    return nieuw


class Geopend:
    """Eén video met zijn analyse, keuzes en maskers; alles wat de browser kan bewerken.

    Een eerder gedane analyse komt vanzelf terug (zie geheugen.py), net als in de app.
    """

    def __init__(self, pad: Path) -> None:
        self.lezer = Beeldlezer(pad)
        werk = geheugen.herstel(pad) or Werk(pad, pad.name)
        self.project = Project([werk])

    @property
    def werk(self) -> Werk:
        return self.project.werken[0]

    @property
    def bewerkt(self) -> bool:
        """Is er iets om te exporteren: een analyse of handmatige maskers?"""
        return self.werk.analyse is not None or bool(self.werk.maskers)

    def analyse(self) -> Analyse:
        """De analyse; zonder analyse (alleen handmatige maskers) een lege."""
        return self.werk.analyse or LEGE_ANALYSE

    def keuze(self) -> Blurkeuze:
        """De blurkeuze zoals de kern die verwacht (net als het zijpaneel van de app)."""
        werk, project = self.werk, self.project
        return Blurkeuze(
            project.standaard,
            dict(werk.afwijkend),
            project.achtergrond,
            list(werk.maskers),
            project.sterkte,
            dict(werk.wissels),
            {s: s in project.soorten for s in Soort if s is not Soort.PERSOON},
        )

    def bewaar(self) -> None:
        """Onthoudt het werk, zodat het na een herstart van de server terugkomt."""
        geheugen.onthoud(self.werk)

    def zet_analyse(self, analyse: Analyse) -> None:
        """Een nieuwe analyse vervangt de keuzes en namen van de vorige (net als in de app)."""
        self.werk.analyse = analyse
        self.werk.afwijkend, self.werk.wissels, self.werk.namen = {}, {}, {}
        self.bewaar()

    def zet_keuze(self, data: dict[str, Any]) -> None:
        """Past aan wat in `data` staat en laat de rest ongemoeid; ValueError bij onzin.

        Algemeen: standaard, achtergrond, sterkte, soorten. Per persoon: `afwijkend` (id naar
        blurmodus, leeg = de standaard volgen) en `namen` (id naar naam, leeg = standaardnaam).
        """
        project, werk = self.project, self.werk
        try:
            algemeen = {k: lees(data[k]) for k, lees in _ALGEMEEN.items() if k in data}
            afwijkend = _wijzig(werk.afwijkend, data.get("afwijkend", {}), Modus)
            namen = _wijzig(werk.namen, data.get("namen", {}), str.strip)
        except (KeyError, TypeError, AttributeError) as fout:
            raise ValueError(str(fout)) from fout
        for naam, waarde in algemeen.items():
            setattr(project, naam, waarde)
        werk.afwijkend, werk.namen = afwijkend, namen
        self.bewaar()

    def zet_maskers(self, data: list[dict[str, Any]]) -> None:
        try:
            maskers = [masker_uit_json(m) for m in data]
        except (KeyError, TypeError, AttributeError) as fout:
            raise ValueError(str(fout)) from fout
        if any(not m.sleutels or m.van > m.tot for m in maskers):
            raise ValueError("onbruikbaar masker")
        self.werk.maskers = maskers
        self.bewaar()

    def info(self) -> dict[str, Any]:
        """Alles wat de pagina nodig heeft om zich op te bouwen, bij openen en na elke wijziging."""
        werk, project = self.werk, self.project
        bereiken = werk.analyse.bereiken() if werk.analyse else {}
        return {
            "naam": werk.titel,
            "breedte": self.lezer.breedte,
            "hoogte": self.lezer.hoogte,
            "fps": self.lezer.fps,
            "aantal": self.lezer.aantal,
            "geanalyseerd": werk.analyse is not None,
            "standaard": project.standaard.value,
            "achtergrond": project.achtergrond,
            "sterkte": project.sterkte.name,
            "soorten": sorted(s.name for s in project.soorten if s is not Soort.PERSOON),
            "personen": [
                {
                    "id": i,
                    "soort": soort_van(i).name,
                    # Leeg = de standaardnaam, die de pagina zelf in de gekozen taal maakt
                    "naam": werk.namen.get(i, ""),
                    "nr": volgnummer(i),
                    "van": van,
                    "tot": tot,
                    "modus": werk.afwijkend[i].value if i in werk.afwijkend else "",
                }
                for i, (van, tot) in sorted(bereiken.items(), key=lambda b: b[1])
            ],
            "maskers": [masker_naar_json(m) for m in werk.maskers],
        }

    def kaders(self, frame: int) -> dict[str, Any]:
        """Wat er in dit frame te zien is: personen en actieve maskers, in beeldpixels."""
        personen = self.analyse().per_frame.get(frame, {})
        return {
            "personen": [
                {"id": i, "box": [p.box.x1, p.box.y1, p.box.x2, p.box.y2]}
                for i, p in personen.items()
            ],
            "maskers": [
                {"index": n, "vorm": m.vorm.value, "punten": m.punten_op(frame)}
                for n, m in enumerate(self.werk.maskers)
                if m.actief(frame)
            ],
        }

    def voorbeeld(self, frame: int, breedte: int, *, geblurd: bool) -> bytes | None:
        """Het frame als JPEG, met de blur van nu als `geblurd`; None buiten de video."""
        beeld = self.lezer.frame(frame)
        if beeld is None:
            return None
        if geblurd:
            personen = self.analyse().per_frame.get(frame, {})
            beeld = blur_frame(beeld, personen, self.keuze(), frame)
        return als_jpeg(beeld, breedte)

    def sluit(self) -> None:
        self.lezer.sluit()
