# PyInstaller-spec: bundelt Cloaky met Python, Qt, OpenVINO en FFmpeg in één map (onedir)
import sys
from importlib.metadata import version
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, copy_metadata

bron = Path(SPECPATH).parent / "cloaky"
icns = str(Path(SPECPATH).parent / "Cloaky.icns")

# De apparaat-plugins van OpenVINO (CPU, GPU, AUTO) worden pas tijdens het draaien op bestandsnaam
# gezocht en zijn dus onzichtbaar voor de analyse van PyInstaller: zonder deze regel start de app
# wel, maar ziet OpenVINO geen enkel rekenapparaat. De NPU-plugin gaat mee (een Intel-NPU wordt
# gebruikt als hij de snelste is); frontends voor andere formaten hebben we niet nodig (alleen
# het eigen IR-formaat) en blijven buiten de bundel.
ongebruikt = ("paddle", "tensorflow", "pytorch", "jax", "onnx", "gguf")
openvino_libs = [
    lib for lib in collect_dynamic_libs("openvino") if not any(n in lib[0].lower() for n in ongebruikt)
]

if sys.platform == "darwin":
    # De libhwloc.dylib in het OpenVINO-wiel laat zich niet met install_name_tool aanpassen ("link
    # edit information does not fill the __LINKEDIT segment"). PyInstaller hoeft zijn install-naam
    # niet te herschrijven (hij staat al goed), dus die ene fout slaan we over.
    from PyInstaller.utils import osx

    _herschrijf = osx._set_dylib_dependency_paths

    def _herschrijf_zonder_hwloc_fout(bestand: str, *args: object) -> None:
        try:
            _herschrijf(bestand, *args)
        except SystemError:
            if "libhwloc" not in bestand:
                raise

    osx._set_dylib_dependency_paths = _herschrijf_zonder_hwloc_fout

a = Analysis(
    [str(bron / "__main__.py")],
    binaries=openvino_libs,
    # thema.qss, icoon en het model; de metadata levert versie en bronlink aan importlib.metadata
    datas=collect_data_files("cloaky") + copy_metadata("cloaky"),
    # Conversietools en telemetrie van OpenVINO zijn niet nodig en gaan bewust niet mee (AVG)
    excludes=["openvino.tools", "openvino_telemetry", "tkinter"],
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
