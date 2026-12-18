#!/usr/bin/env bash
# Bouwt Cloaky-<versie>-macos-<arch>.dmg: PyInstaller (.app) + ad-hoc handtekening + dmg.
# Aanroep vanuit de repo-root, na `pip install ".[bouw]"`: packaging/macos/bouw.sh
set -euo pipefail

versie=$(python -c "import cloaky; print(cloaky.__version__)")
arch=$(uname -m)
dmg="dist/Cloaky-${versie}-macos-${arch}.dmg"

# .icns uit het Windows-icoon: één 256 px-beeld, door iconutil naar alle formaten geschaald
iconen=$(mktemp -d)/Cloaky.iconset
mkdir -p "$iconen"
sips -s format png cloaky/gui/cloaky.ico --out "$iconen/icon_256x256.png" >/dev/null
iconutil -c icns "$iconen" -o Cloaky.icns

# De dylibs in het OpenVINO-wiel laten zich door PyInstaller niet herschrijven of ondertekenen
# (install_name_tool/codesign: "internal error"); eerst de oude handtekening eraf en opnieuw
# ad-hoc ondertekenen maakt ze weer bewerkbaar
for lib in "$(python -c 'import openvino, pathlib; print(pathlib.Path(openvino.__file__).parent / "libs")')"/*.{dylib,so}; do
  codesign --remove-signature "$lib"
  codesign --force --sign - "$lib"
done

pyinstaller --noconfirm packaging/cloaky.spec

# Apple-chips starten alleen app-code met een geldige handtekening; zonder ontwikkelaarsaccount
# kan dat alleen ad-hoc ("-"). Gatekeeper vraagt de gebruiker dan eenmalig om bevestiging.
codesign --force --deep --sign - dist/Cloaky.app

# dmg met de app en een snelkoppeling naar Programma's, zodat slepen genoeg is
bron=$(mktemp -d)
cp -R dist/Cloaky.app "$bron/"
ln -s /Applications "$bron/Applications"
hdiutil create -volname "Cloaky ${versie}" -srcfolder "$bron" -ov -format UDZO "$dmg"
echo "$dmg"
