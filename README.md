# Cloaky

Cloaky is een Windows 11-app die gezichten of complete personen in opgenomen camerabeelden onherkenbaar maakt. Je kiest wie geblurd wordt; Cloaky volgt die personen over alle frames en exporteert een nieuwe video. Het origineel blijft onaangeroerd.

> **Status:** in ontwikkeling. Er is nog geen bruikbare versie.

## Privacy (AVG)

- **Volledig offline.** Geen netwerkverkeer, geen telemetrie, geen updates of modeldownloads tijdens gebruik.
- **Geen beeld de deur uit.** Alles draait op de eigen pc; modellen gaan met de installer mee.
- **Geen camerabeelden in deze repo.** `.gitignore` en een pre-commit-controle weren video's, Sense-exports en projectdata.

## Geplande functies

- Bronnen: MP4, MKV, AVI, MOV en Sense-exports (TKH), tot 8K.
- Personen automatisch detecteren en volgen; kiezen tussen *Selectie*, *Iedereen behalve selectie* en *Iedereen*.
- Per persoon het gezicht of de hele persoon blurren, met handmatige maskers en sleutelframes voor correcties.
- Draait op een Intel Core i5 (12e generatie) met geïntegreerde GPU via OpenVINO.

## Ontwikkelen

Vereist: Python 3.12 op Windows 11.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
pre-commit install          # controles bij elke commit
python -m cloaky            # app starten
```

Bij elke commit en in CI draaien dezelfde controles: `ruff` (lint en opmaak), `mypy` (types), `vulture` (dode code) en `pytest`.

## Projectstructuur

```text
cloaky/
  kern/      # video, modellen, tracking en blur; kent geen Qt
  gui/       # PySide6-interface en thema.qss; roept alleen de kern aan
  teksten.py # alle Nederlandse UI-teksten op één plek
tests/       # pytest, spiegelt de pakketstructuur
```

## Modellen

Cloaky gebruikt [Ultralytics YOLO26](https://docs.ultralytics.com/models/yolo26/)-pose voor personen en hoofdposities, geëxporteerd naar OpenVINO, plus een re-identificatiemodel uit de OpenVINO Open Model Zoo. Modelbestanden staan niet in de repo; ze worden apart geëxporteerd en met de installer meegeleverd.

## Licentie

Cloaky is vrije software onder de [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0). De YOLO-modellen van Ultralytics vallen onder dezelfde licentie.
