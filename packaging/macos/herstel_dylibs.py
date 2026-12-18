"""Haalt de handtekening van de OpenVINO-dylibs eraf en maakt hun __LINKEDIT-segment weer sluitend.

Een deel van de dylibs in het OpenVINO-wiel (libhwloc, libtbb, ...) heeft 16 bytes na de
handtekening; daardoor weigeren install_name_tool en codesign ze ("internal error"), en dus ook
PyInstaller. Na deze stap zijn ze onbetekend en bewerkbaar; PyInstaller en bouw.sh tekenen ze
opnieuw (ad-hoc).
"""

from pathlib import Path

import lief
import openvino

for lib in sorted((Path(openvino.__file__).parent / "libs").glob("*.*")):
    binair = lief.MachO.parse(str(lib)) if lib.suffix in (".dylib", ".so") else None
    if binair and binair.at(0).remove_signature():
        binair.write(str(lib))
