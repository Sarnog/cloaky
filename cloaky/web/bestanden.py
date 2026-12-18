"""De invoer- en uitvoermap van de webversie: wat de gebruiker ziet, uploadt en downloadt."""

import shutil
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path

from cloaky.web import vertaling

# Dezelfde bronnen als de app zelf (zie FILTER_VIDEO in de taalbestanden)
VIDEO_EXTENSIES = frozenset({".mp4", ".m4v", ".mkv", ".avi", ".mov"})
# Een upload die onderweg stukgaat blijft hier staan tot hij af is, nooit onder de echte naam
DEEL = ".deel"
# Zoveel ruimte blijft altijd vrij op de schijf, zodat een upload de server niet volzet
RESERVE_BYTES = 512 * 1024**2


class BestandsFout(Exception):
    """Een fout die de gebruiker moet horen: `sleutel` is de tekst (zie vertaling.py), `status`
    de HTTP-statuscode en `reden` wat de tekst nog invult."""

    def __init__(self, sleutel: str, status: int = 400, reden: str = "") -> None:
        super().__init__(sleutel)
        self.status, self.reden = status, reden


@dataclass(frozen=True)
class Bestand:
    naam: str
    grootte: int
    # Een map (een Sense-export) in plaats van één bestand
    map: bool = False


def _grootte(pad: Path) -> int:
    """De grootte van een bestand, of van alles in een map."""
    if pad.is_file():
        return pad.stat().st_size
    return sum(f.stat().st_size for f in pad.rglob("*") if f.is_file())


def _opruimen(pad: Path) -> None:
    """Verwijdert een bestand of een hele map."""
    if pad.is_dir():
        shutil.rmtree(pad)
    else:
        pad.unlink(missing_ok=True)


class Map:
    """Een platte map met bestanden (en, voor Sense-exports, mappen). Namen komen van buiten en
    worden streng gecontroleerd."""

    def __init__(
        self, pad: Path, extensies: frozenset[str] | None = None, *, mappen: bool = False
    ) -> None:
        self.pad = pad
        self._extensies = extensies
        self._mappen = mappen
        pad.mkdir(parents=True, exist_ok=True)
        # Bij het starten loopt er geen upload: wat er nog staat is van een eerdere crash
        for rest in pad.glob(f"*{DEEL}"):
            _opruimen(rest)

    def lijst(self) -> list[Bestand]:
        """De bestanden en mappen, nieuwste eerst; onvoltooide uploads blijven buiten beeld."""
        items = [p for p in self.pad.iterdir() if p.suffix != DEEL and self._toegestaan(p)]
        items.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [Bestand(p.name, _grootte(p), p.is_dir()) for p in items]

    def bestand(self, naam: str) -> Path:
        """Het pad van een bestaand bestand (of map) in deze map; een naam met mappen mag niet."""
        pad = self._pad(naam)
        if not self._toegestaan(pad):
            raise BestandsFout(vertaling.FOUT_NIET_GEVONDEN, 404)
        return pad

    def verwijder(self, naam: str) -> None:
        _opruimen(self.bestand(naam))

    async def ontvang(self, naam: str, stukken: AsyncIterator[bytes], verwacht: int | None) -> None:
        """Schrijft een upload stuk voor stuk weg; er wordt nooit alles in het geheugen gehouden."""
        pad = self._pad(naam)
        if not self._extensies_ok(pad):
            raise BestandsFout(vertaling.FOUT_NAAM)
        if pad.exists():
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409)
        deel = pad.with_name(pad.name + DEEL)
        await self._schrijf(deel, stukken, verwacht)
        deel.replace(pad)

    def begin_map(self, naam: str) -> None:
        """Maakt de plek voor een map die stukje bij beetje binnenkomt (zie `ontvang_in`)."""
        pad = self._pad(naam)
        if not self._mappen or pad.exists():
            raise BestandsFout(
                vertaling.FOUT_BESTAAT_AL if self._mappen else vertaling.FOUT_NAAM, 409
            )
        try:
            pad.with_name(pad.name + DEEL).mkdir()
        except FileExistsError as fout:
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409) from fout

    async def ontvang_in(
        self, naam: str, relatief: str, stukken: AsyncIterator[bytes], verwacht: int | None
    ) -> None:
        """Eén bestand van een map die binnenkomt, op zijn plek (`relatief`, gescheiden door /)."""
        deel = self._pad(naam).with_name(naam + DEEL)
        delen = relatief.split("/")
        if any(d in ("", ".", "..") or "\\" in d or "\0" in d for d in delen):
            raise BestandsFout(vertaling.FOUT_NAAM)
        doel = deel.joinpath(*delen)
        if not deel.is_dir():
            raise BestandsFout(vertaling.FOUT_NIET_GEVONDEN, 404)
        doel.parent.mkdir(parents=True, exist_ok=True)
        await self._schrijf(doel, stukken, verwacht)

    def rond_map_af(self, naam: str) -> None:
        """De map is binnen: vanaf nu staat hij onder zijn echte naam in de lijst."""
        pad = self._pad(naam)
        deel = pad.with_name(pad.name + DEEL)
        if not deel.is_dir():
            raise BestandsFout(vertaling.FOUT_NIET_GEVONDEN, 404)
        deel.replace(pad)

    def breek_map_af(self, naam: str) -> None:
        """Een upload die niet doorgaat: wat al binnen was verdwijnt weer."""
        pad = self._pad(naam)
        _opruimen(pad.with_name(pad.name + DEEL))

    async def _schrijf(
        self, pad: Path, stukken: AsyncIterator[bytes], verwacht: int | None
    ) -> None:
        if verwacht and verwacht > shutil.disk_usage(self.pad).free - RESERVE_BYTES:
            raise BestandsFout(vertaling.FOUT_SCHIJF_VOL, 507)
        try:
            # Exclusief aanmaken: een tweede upload met dezelfde naam wordt direct geweigerd
            uit = pad.open("xb")
        except FileExistsError as fout:
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409) from fout
        try:
            with uit:
                async for stuk in stukken:
                    uit.write(stuk)
        except BaseException:
            # Verbroken verbinding, volle schijf of annuleren: geen half bestand laten liggen
            pad.unlink(missing_ok=True)
            raise

    def _extensies_ok(self, pad: Path) -> bool:
        return self._extensies is None or pad.suffix.lower() in self._extensies

    def _toegestaan(self, pad: Path) -> bool:
        if pad.is_dir():
            return self._mappen
        return pad.is_file() and self._extensies_ok(pad)

    def _pad(self, naam: str) -> Path:
        # Alleen een kale naam: geen mappen erin, geen verborgen bestanden
        if not naam or Path(naam).name != naam or naam.startswith("."):
            raise BestandsFout(vertaling.FOUT_NAAM)
        return self.pad / naam
