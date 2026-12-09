"""Cloaky: maakt gezichten en personen in opgenomen camerabeelden onherkenbaar, volledig offline."""

from importlib.metadata import metadata

# Eén bron voor versie en bronlink: pyproject.toml, ook in de installer via de metadata
_metadata = metadata("cloaky")
__version__ = _metadata["Version"]
# Project-URL's staan als "Label, https://…"
BRONCODE_URL = dict(u.split(", ", 1) for u in _metadata.get_all("Project-URL", []))["Broncode"]
