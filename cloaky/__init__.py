"""Cloaky: maakt gezichten en personen in opgenomen camerabeelden onherkenbaar, volledig offline."""

import os
from importlib.metadata import metadata

# Privacy (AVG): bij een installatie met pip (de webversie op Linux of in een container) hoort
# openvino-telemetry erbij, dat gebruiksgegevens naar Google Analytics stuurt. Dat staat uit,
# vóórdat OpenVINO geladen wordt; de Windows-setup bevat dat pakket niet eens.
os.environ.setdefault("OPENVINO_TELEMETRY_OPTOUT", "1")

# Eén bron voor versie en bronlink: pyproject.toml, ook in de installer via de metadata
_metadata = metadata("cloaky")
__version__ = _metadata["Version"]
# Project-URL's staan als "Label, https://…"
BRONCODE_URL = dict(u.split(", ", 1) for u in _metadata.get_all("Project-URL", []))["Broncode"]
