"""Alle Nederlandse UI-teksten op één plek."""

from cloaky import BRONCODE_URL, __version__

APP_NAAM = "Cloaky"
VENSTERTITEL = f"{APP_NAAM} {__version__}"
LEGE_STAAT = "Open een video om te beginnen."

MENU_HELP = "&Help"
MENU_OVER = f"&Over {APP_NAAM}"

# Over-venster: AGPL vraagt om een zichtbare licentievermelding met verwijzing naar de broncode
OVER_TITEL = f"Over {APP_NAAM}"
OVER_TEKST = f"""
<h3>{APP_NAAM} {__version__}</h3>
<p>Maakt gezichten en personen in opgenomen camerabeelden onherkenbaar.
Alles draait op deze pc; er gaat geen beeld de deur uit.</p>
<p>Vrije software onder de GNU Affero General Public License v3.0, zonder enige garantie.
Broncode: <a href="{BRONCODE_URL}">{BRONCODE_URL}</a></p>
"""
OVER_ONDERDELEN = "<p><b>Onderdelen</b><br>OpenVINO {openvino}<br>FFmpeg {ffmpeg}<br>Qt {qt}</p>"
OVER_APPARATEN = "<p><b>Rekenapparaten</b><br>{apparaten}</p>"
