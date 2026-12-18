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


class Map:
    """Een platte map met bestanden. Namen komen van buiten en worden streng gecontroleerd."""

    def __init__(self, pad: Path, extensies: frozenset[str] | None = None) -> None:
        self.pad = pad
        self._extensies = extensies
        pad.mkdir(parents=True, exist_ok=True)
        # Bij het starten loopt er geen upload: wat er nog staat is van een eerdere crash
        for rest in pad.glob(f"*{DEEL}"):
            rest.unlink()

    def lijst(self) -> list[Bestand]:
        """De bestanden, nieuwste eerst; onvoltooide uploads blijven buiten beeld."""
        bestanden = [
            p
            for p in self.pad.iterdir()
            if p.is_file() and p.suffix != DEEL and self._toegestaan(p)
        ]
        bestanden.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [Bestand(p.name, p.stat().st_size) for p in bestanden]

    def bestand(self, naam: str) -> Path:
        """Het pad van een bestaand bestand in deze map; een naam met mappen wordt geweigerd."""
        pad = self._pad(naam)
        if not pad.is_file():
            raise BestandsFout(vertaling.FOUT_NIET_GEVONDEN, 404)
        return pad

    def verwijder(self, naam: str) -> None:
        self.bestand(naam).unlink()

    async def ontvang(self, naam: str, stukken: AsyncIterator[bytes], verwacht: int | None) -> None:
        """Schrijft een upload stuk voor stuk weg; er wordt nooit alles in het geheugen gehouden."""
        pad = self._pad(naam)
        if pad.exists():
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409)
        if verwacht and verwacht > shutil.disk_usage(self.pad).free - RESERVE_BYTES:
            raise BestandsFout(vertaling.FOUT_SCHIJF_VOL, 507)
        deel = pad.with_name(pad.name + DEEL)
        try:
            # Exclusief aanmaken: een tweede upload met dezelfde naam wordt direct geweigerd
            uit = deel.open("xb")
        except FileExistsError as fout:
            raise BestandsFout(vertaling.FOUT_BESTAAT_AL, 409) from fout
        try:
            with uit:
                async for stuk in stukken:
                    uit.write(stuk)
            deel.replace(pad)
        except BaseException:
            # Verbroken verbinding, volle schijf of annuleren: geen half bestand laten liggen
            deel.unlink(missing_ok=True)
            raise

    def _toegestaan(self, pad: Path) -> bool:
        return self._extensies is None or pad.suffix.lower() in self._extensies

    def _pad(self, naam: str) -> Path:
        # Alleen een kale bestandsnaam: geen mappen, geen verborgen bestanden, geen ongewenst type
        pad = self.pad / naam
        if not naam or Path(naam).name != naam or naam.startswith(".") or not self._toegestaan(pad):
            raise BestandsFout(vertaling.FOUT_NAAM)
        return pad
