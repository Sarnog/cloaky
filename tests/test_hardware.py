"""Geheugenbudget: wachtrijen krimpen bij weinig geheugen en blijven begrensd bij veel."""

import pytest

from cloaky.kern import hardware
from cloaky.kern.hardware import frames_in_budget

MB = 2**20
FRAME_8K = 7680 * 4320 * 3


def _geheugen(monkeypatch: pytest.MonkeyPatch, totaal: int, vrij: int) -> None:
    monkeypatch.setattr(hardware, "geheugen_mb", lambda: totaal)
    monkeypatch.setattr(hardware, "vrij_mb", lambda: vrij)


def test_ruime_pc_haalt_het_maximum(monkeypatch: pytest.MonkeyPatch) -> None:
    _geheugen(monkeypatch, 32_768, 24_000)
    assert frames_in_budget(FRAME_8K, 8, 2, 6) == 6


def test_weinig_geheugen_geeft_het_minimum_maar_nooit_nul(monkeypatch: pytest.MonkeyPatch) -> None:
    _geheugen(monkeypatch, 4096, 500)
    assert frames_in_budget(FRAME_8K, 8, 2, 6) == 2


def test_vrij_geheugen_telt_mee(monkeypatch: pytest.MonkeyPatch) -> None:
    # 8 GB in totaal (1 GB budget) maar bijna alles in gebruik: een derde van 1,5 GB vrij
    _geheugen(monkeypatch, 8192, 1536)
    assert frames_in_budget(FRAME_8K, 8, 1, 100) == 512 * MB // FRAME_8K


def test_vrij_geheugen_op_macos_telt_vrij_inactief_en_speculatief() -> None:
    vm_stat = """Mach Virtual Memory Statistics: (page size of 16384 bytes)
Pages free:                               1000.
Pages active:                             5000.
Pages inactive:                           2000.
Pages speculative:                         500.
"""
    assert hardware._vrij_macos(vm_stat) == 3500 * 16384 // MB


def test_meting_van_dit_proces_is_plausibel() -> None:
    assert hardware.geheugen_mb() >= hardware.vrij_mb() > 0
    assert hardware.kernen() >= 1
    assert hardware.piek_mb() > 0
