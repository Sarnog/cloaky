# PyInstaller-spec: bundelt Cloaky met Python, Qt, OpenVINO en FFmpeg in één map (onedir)
import sys
from importlib.metadata import version
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

bron = Path(SPECPATH).parent / "cloaky"
icns = str(Path(SPECPATH).parent / "Cloaky.icns")

# Wat de app en de webversie delen (OpenVINO-bibliotheken, uitsluitingen): zie bundel.py
sys.path.insert(0, SPECPATH)
from bundel import UITSLUITEN, openvino_libs  # noqa: E402

a = Analysis(
    [str(bron / "__main__.py")],
    binaries=openvino_libs(),
    # thema.qss, icoon en het model; de metadata levert versie en bronlink aan importlib.metadata
    datas=collect_data_files("cloaky") + copy_metadata("cloaky"),
    excludes=[*UITSLUITEN, "tkinter"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="Cloaky",
    # Windows: .ico in de exe; macOS: .icns, door packaging/macos/bouw.sh klaargezet
    icon=str(bron / "gui" / "cloaky.ico") if sys.platform == "win32" else icns,
    console=False,
)
verzameling = COLLECT(exe, a.binaries, a.datas, name="Cloaky")

if sys.platform == "darwin":
    # De .app-map die in de dmg komt. Zonder Apple-ontwikkelaarsaccount is hij niet genotariseerd:
    # bouw.sh zet een ad-hoc handtekening (verplicht op Apple-chips), de gebruiker bevestigt eenmalig
    BUNDLE(
        verzameling,
        name="Cloaky.app",
        icon=icns,
        bundle_identifier="nl.sarnog.cloaky",
        version=version("cloaky"),
        info_plist={"NSHighResolutionCapable": True, "LSMinimumSystemVersion": "12.0"},
    )
