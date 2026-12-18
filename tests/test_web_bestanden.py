"""Invoer en uitvoer van de webversie: veilige namen, uploads en opruimen."""

import asyncio
import shutil
from collections.abc import AsyncIterator
from pathlib import Path
from typing import NamedTuple

import pytest

from cloaky.web import bestanden
from cloaky.web.bestanden import BestandsFout, Map

VIDEO = frozenset({".mp4"})


async def _stukken(*delen: bytes) -> AsyncIterator[bytes]:
    for deel in delen:
        yield deel


def test_upload_komt_in_de_lijst_zonder_deelbestand(tmp_path: Path) -> None:
    map_ = Map(tmp_path, VIDEO)
    asyncio.run(map_.ontvang("a.mp4", _stukken(b"ab", b"cd"), 4))
    assert [(b.naam, b.grootte) for b in map_.lijst()] == [("a.mp4", 4)]
    assert not list(tmp_path.glob(f"*{bestanden.DEEL}"))


@pytest.mark.parametrize("naam", ["../a.mp4", "map/a.mp4", ".verborgen.mp4", "a.exe", ""])
def test_onveilige_namen_worden_geweigerd(tmp_path: Path, naam: str) -> None:
    with pytest.raises(BestandsFout) as fout:
        asyncio.run(Map(tmp_path, VIDEO).ontvang(naam, _stukken(b"x"), 1))
    assert fout.value.status == 400


def test_bestaand_bestand_wordt_niet_overschreven(tmp_path: Path) -> None:
    (tmp_path / "a.mp4").write_bytes(b"oud")
    with pytest.raises(BestandsFout) as fout:
        asyncio.run(Map(tmp_path, VIDEO).ontvang("a.mp4", _stukken(b"nieuw"), 5))
    assert fout.value.status == 409
    assert (tmp_path / "a.mp4").read_bytes() == b"oud"


def test_gelijktijdige_upload_met_dezelfde_naam_wordt_geweigerd(tmp_path: Path) -> None:
    map_ = Map(tmp_path, VIDEO)

    async def tweede() -> None:
        async def stukken() -> AsyncIterator[bytes]:
            # Terwijl de eerste upload bezig is, komt de tweede met dezelfde naam binnen
            with pytest.raises(BestandsFout) as fout:
                await map_.ontvang("a.mp4", _stukken(b"x"), 1)
            assert fout.value.status == 409
            yield b"eerste"

        await map_.ontvang("a.mp4", stukken(), None)

    asyncio.run(tweede())
    assert (tmp_path / "a.mp4").read_bytes() == b"eerste"


def test_restant_van_een_crash_wordt_bij_het_starten_opgeruimd(tmp_path: Path) -> None:
    (tmp_path / f"a.mp4{bestanden.DEEL}").write_bytes(b"half")
    Map(tmp_path, VIDEO)
    assert list(tmp_path.iterdir()) == []


def test_afgebroken_upload_laat_niets_achter(tmp_path: Path) -> None:
    async def stukken() -> AsyncIterator[bytes]:
        yield b"half"
        raise ConnectionError

    with pytest.raises(ConnectionError):
        asyncio.run(Map(tmp_path, VIDEO).ontvang("a.mp4", stukken(), None))
    assert list(tmp_path.iterdir()) == []


def test_upload_die_niet_past_wordt_vooraf_geweigerd(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Schijf(NamedTuple):
        free: int

    monkeypatch.setattr(shutil, "disk_usage", lambda _: Schijf(bestanden.RESERVE_BYTES))
    with pytest.raises(BestandsFout) as fout:
        asyncio.run(Map(tmp_path, VIDEO).ontvang("a.mp4", _stukken(b"x"), 1))
    assert fout.value.status == 507


def test_verwijderen_en_onbekend_bestand(tmp_path: Path) -> None:
    map_ = Map(tmp_path, VIDEO)
    (tmp_path / "a.mp4").write_bytes(b"x")
    map_.verwijder("a.mp4")
    assert map_.lijst() == []
    with pytest.raises(BestandsFout) as fout:
        map_.bestand("a.mp4")
    assert fout.value.status == 404
