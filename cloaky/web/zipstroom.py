"""Een map (een Sense-export) als zip, terwijl hij verstuurd wordt: nooit alles in het geheugen
en nooit een tijdelijke kopie op de schijf."""

import io
import zipfile
from collections.abc import Iterator
from pathlib import Path

# Zoveel bytes per keer van de schijf; ook de grootte van de stukken die de browser krijgt
STUK = 1024 * 1024


class _Buffer(io.RawIOBase):
    """Vangt wat zipfile schrijft op, zodat wij het stuk voor stuk kunnen versturen."""

    def __init__(self) -> None:
        self._stukken: list[bytes] = []

    def writable(self) -> bool:
        return True

    def write(self, b: bytes | bytearray | memoryview) -> int:  # type: ignore[override]
        self._stukken.append(bytes(b))
        return len(b)

    def leeg(self) -> bytes:
        stuk, self._stukken = b"".join(self._stukken), []
        return stuk


def zip_van_map(map_: Path) -> Iterator[bytes]:
    """De zip van alles in `map_`, met de mapnaam als bovenste map (zoals een export hoort)."""
    buffer = _Buffer()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as zipbestand:
        for pad in sorted(p for p in map_.rglob("*") if p.is_file()):
            info = zipfile.ZipInfo.from_file(pad, pad.relative_to(map_.parent).as_posix())
            # Zip64, want een export is vaak groter dan 4 GB
            with pad.open("rb") as bron, zipbestand.open(info, "w", force_zip64=True) as doel:
                while stuk := bron.read(STUK):
                    doel.write(stuk)
                    if data := buffer.leeg():
                        yield data
    if data := buffer.leeg():
        yield data
