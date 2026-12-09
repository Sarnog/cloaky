"""Over-venster en systeeminfo: licentievermelding en geladen onderdelen."""

from pytestqt.qtbot import QtBot

from cloaky import BRONCODE_URL
from cloaky.gui.hoofdvenster import Hoofdvenster
from cloaky.gui.over import over_venster
from cloaky.kern.systeem import systeeminfo


def test_systeeminfo_vindt_minstens_de_cpu() -> None:
    assert any(a.startswith("CPU: ") for a in systeeminfo().apparaten)


def test_over_venster_toont_bronlink(qtbot: QtBot) -> None:
    hoofdvenster = Hoofdvenster()
    qtbot.addWidget(hoofdvenster)
    assert f'href="{BRONCODE_URL}"' in over_venster(hoofdvenster).text()
