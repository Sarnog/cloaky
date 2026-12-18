# PyInstaller-spec van de webversie: een draagbare map met Python, OpenVINO en FFmpeg, zonder Qt.
# Uitpakken en CloakyWeb.exe starten is genoeg: geen Python, geen installatie, geen beheerder.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

sys.path.insert(0, SPECPATH)
from bundel import UITSLUITEN, openvino_libs  # noqa: E402

bron = Path(SPECPATH).parent / "cloaky"

a = Analysis(
    [str(bron / "web" / "__main__.py")],
    binaries=openvino_libs(),
    # De pagina (web/static), de modellen en de taalbestanden; de metadata geeft de versie
    datas=collect_data_files("cloaky") + copy_metadata("cloaky"),
    # uvicorn laadt zijn onderdelen op naam, dus PyInstaller ziet ze niet vanzelf
    hiddenimports=collect_submodules("uvicorn"),
    excludes=[*UITSLUITEN, "tkinter", "PySide6", "shiboken6"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="CloakyWeb",
    # Met console: daar staat de link met het toegangstoken, en sluit je het venster, dan stopt hij
    console=True,
)
COLLECT(exe, a.binaries, a.datas, name="CloakyWeb")
