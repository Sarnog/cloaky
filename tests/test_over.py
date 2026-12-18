"""Over-venster en systeeminfo: licentievermelding, geladen onderdelen en foutmelding."""

from typing import Any, cast

import openvino as ov
import pytest
from pytestqt.qtbot import QtBot

from cloaky import BRONCODE_URL, teksten
from cloaky.gui.help import help_html
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.over import over_venster
from cloaky.kern import systeem
from cloaky.kern.systeem import beschrijving, systeeminfo


def test_systeeminfo_vindt_minstens_de_cpu() -> None:
    assert any(a.startswith("CPU: ") for a in systeeminfo().apparaten)


def test_over_venster_toont_bronlink_en_prestatie(qtbot: QtBot) -> None:
    hoofdvenster = Hoofdvenster()
    qtbot.addWidget(hoofdvenster)
    tekst = over_venster(hoofdvenster, "GPU: test \u00b7 9.9 fps").text()
    assert f'href="{BRONCODE_URL}"' in tekst
    assert "9.9 fps" in tekst


def test_zonder_apparaten_geeft_duidelijke_fout(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Zoals in de kapotte 0.2.0-bundel: OpenVINO ziet geen enkel apparaat
    monkeypatch.setattr(ov.Core, "available_devices", property(lambda _: []))
    hoofdvenster = Hoofdvenster()
    qtbot.addWidget(hoofdvenster)
    assert teksten.FOUT_GEEN_CPU in over_venster(hoofdvenster, "-").text()


def test_zelftest_draait_het_model() -> None:
    systeem.zelftest()


def test_help_noemt_elke_sneltoets_uit_de_menus() -> None:
    tekst = help_html()
    for toets in ("Ctrl+E", "Ctrl+G", "Home / End", "Ctrl+D", "Ctrl+0"):
        assert toets in tekst


class _NepGpu:
    def __init__(self, geheugen: object) -> None:
        self._geheugen = geheugen

    def get_property(self, _apparaat: str, naam: str) -> object:
        if naam == "FULL_DEVICE_NAME":
            return "Intel UHD (iGPU)"
        if isinstance(self._geheugen, Exception):
            raise self._geheugen
        return self._geheugen


def test_gpu_beschrijving_toont_geheugen_en_valt_veilig_terug() -> None:
    assert beschrijving(cast(Any, _NepGpu(4 * 2**30)), "GPU") == "GPU: Intel UHD (iGPU), 4.0 GB"
    # Een driver die de eigenschap niet kent, laat de naam gewoon staan
    assert beschrijving(cast(Any, _NepGpu(RuntimeError())), "GPU") == "GPU: Intel UHD (iGPU)"
    assert beschrijving(cast(Any, _NepGpu(0)), "CPU") == "CPU: Intel UHD (iGPU)"
