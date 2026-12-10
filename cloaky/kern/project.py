"""Een project bewaren en heropenen: analyse, keuzes, namen en maskers van alle camera's.

Eén bestand (.cloaky): de keuzes als JSON, de analyse als getallenreeksen (compact, ook voor
lange video's). De video's zelf staan er niet in, alleen hun pad; er gaat niets naar buiten.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from cloaky.kern.analyse import Analyse
from cloaky.kern.blur import Modus, Sterkte
from cloaky.kern.masker import Masker, Vorm
from cloaky.kern.typen import AANTAL_PUNTEN, Box, PersonenPerFrame, Persoon

EXTENSIE = ".cloaky"
# Versie van het bestandsformaat; een nieuwere versie wordt niet half gelezen
VERSIE = 1


@dataclass
class Werk:
    """Het werk aan één video of camera."""

    pad: Path
    titel: str
    analyse: Analyse | None = None
    afwijkend: dict[int, Modus] = field(default_factory=dict)
    maskers: list[Masker] = field(default_factory=list)
    wissels: dict[int, frozenset[int]] = field(default_factory=dict)
    namen: dict[int, str] = field(default_factory=dict)


@dataclass
class Project:
    werken: list[Werk]
    # Cameranamen bij een Sense-export met meer camera's (anders leeg)
    camera_namen: list[str] = field(default_factory=list)
    standaard: Modus = Modus.PERSOON
    achtergrond: bool = False
    sterkte: Sterkte = Sterkte.NORMAAL


def bewaar(project: Project, pad: Path) -> None:
    """Schrijft het project naar `pad` (via een tijdelijk bestand: nooit half opgeslagen)."""
    meta = {
        "versie": VERSIE,
        "camera_namen": project.camera_namen,
        "standaard": project.standaard.value,
        "achtergrond": project.achtergrond,
        "sterkte": project.sterkte.name,
        "werken": [_naar_json(w) for w in project.werken],
    }
    arrays: dict[str, np.ndarray] = {"meta": np.array(json.dumps(meta))}
    for i, werk in enumerate(project.werken):
        if werk.analyse:
            arrays |= {f"{i}_{k}": v for k, v in _naar_arrays(werk.analyse.per_frame).items()}
    tijdelijk = pad.with_name(pad.name + ".tmp")
    with tijdelijk.open("wb") as uit:
        np.savez_compressed(uit, **arrays)  # type: ignore[arg-type]
    tijdelijk.replace(pad)


def laad(pad: Path) -> Project:
    """Leest een project; geeft ValueError bij een bestand dat geen (bruikbaar) project is."""
    try:
        with np.load(pad, allow_pickle=False) as bestand:
            meta = json.loads(str(bestand["meta"]))
            if meta["versie"] != VERSIE:
                raise ValueError(f"onbekende projectversie {meta['versie']}")
            werken = []
            for i, w in enumerate(meta["werken"]):
                werk = _uit_json(w)
                if w["apparaat"] is not None:
                    arrays = {k: bestand[f"{i}_{k}"] for k in ("f", "id", "box", "zeker", "punten")}
                    werk.analyse = Analyse(_uit_arrays(arrays), w["apparaat"])
                werken.append(werk)
    except (KeyError, OSError, ValueError) as fout:
        raise ValueError(f"{pad.name} is geen geldig Cloaky-project") from fout
    return Project(
        werken,
        meta["camera_namen"],
        Modus(meta["standaard"]),
        bool(meta["achtergrond"]),
        # Projecten uit versie 1.1 kennen de blurkracht nog niet
        Sterkte[meta.get("sterkte", "NORMAAL")],
    )


def _naar_json(werk: Werk) -> dict[str, object]:
    return {
        "pad": str(werk.pad),
        "titel": werk.titel,
        "apparaat": werk.analyse.apparaat if werk.analyse else None,
        "afwijkend": {str(i): m.value for i, m in werk.afwijkend.items()},
        "wissels": {str(i): sorted(f) for i, f in werk.wissels.items()},
        "namen": {str(i): n for i, n in werk.namen.items()},
        "maskers": [
            {
                "vorm": m.vorm.value,
                "sleutels": {str(f): [list(p) for p in ps] for f, ps in m.sleutels.items()},
                "van": m.van,
                "tot": m.tot,
                "blurren": m.blurren,
                "naam": m.naam,
            }
            for m in werk.maskers
        ],
    }


def _uit_json(w: dict[str, object]) -> Werk:
    return Werk(
        Path(str(w["pad"])),
        str(w["titel"]),
        afwijkend={int(i): Modus(m) for i, m in w["afwijkend"].items()},  # type: ignore[attr-defined]
        wissels={int(i): frozenset(f) for i, f in w["wissels"].items()},  # type: ignore[attr-defined]
        namen={int(i): n for i, n in w["namen"].items()},  # type: ignore[attr-defined]
        maskers=[
            Masker(
                Vorm(m["vorm"]),
                {int(f): tuple((x, y) for x, y in ps) for f, ps in m["sleutels"].items()},
                m["van"],
                m["tot"],
                m["blurren"],
                m["naam"],
            )
            for m in w["maskers"]  # type: ignore[attr-defined]
        ],
    )


def _naar_arrays(per_frame: PersonenPerFrame) -> dict[str, np.ndarray]:
    """Alle personen van alle frames als platte reeksen: één rij per persoon per frame."""
    rijen = [(f, i, p) for f, personen in sorted(per_frame.items()) for i, p in personen.items()]
    return {
        "f": np.array([r[0] for r in rijen], np.int64),
        "id": np.array([r[1] for r in rijen], np.int64),
        "box": np.array([(p.box.x1, p.box.y1, p.box.x2, p.box.y2) for *_, p in rijen], np.float32),
        "zeker": np.array([p.zekerheid for *_, p in rijen], np.float32),
        "punten": np.array([p.punten for *_, p in rijen], np.float32).reshape(-1, AANTAL_PUNTEN, 3),
    }


def _uit_arrays(a: dict[str, np.ndarray]) -> PersonenPerFrame:
    per_frame: PersonenPerFrame = {}
    for f, i, box, zeker, punten in zip(
        a["f"], a["id"], a["box"], a["zeker"], a["punten"], strict=True
    ):
        per_frame.setdefault(int(f), {})[int(i)] = Persoon(
            Box(*map(float, box)), punten, float(zeker)
        )
    return per_frame
