# PyInstaller-spec: bundelt Cloaky met Python, Qt, OpenVINO en FFmpeg in één map (onedir)
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, copy_metadata

bron = Path(SPECPATH).parent / "cloaky"

a = Analysis(
    [str(bron / "__main__.py")],
    # thema.qss en het icoon; de metadata levert versie en bronlink aan importlib.metadata
    datas=collect_data_files("cloaky") + copy_metadata("cloaky"),
    # Conversietools en telemetrie van OpenVINO zijn niet nodig en gaan bewust niet mee (AVG)
    excludes=["openvino.tools", "openvino_telemetry", "tkinter"],
)
exe = EXE(
    PYZ(a.pure),
    a.scripts,
    exclude_binaries=True,
    name="Cloaky",
    icon=str(bron / "gui" / "cloaky.ico"),
    console=False,
)
COLLECT(exe, a.binaries, a.datas, name="Cloaky")
