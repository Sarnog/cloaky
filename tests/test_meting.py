"""Meting: een kort stuk video, elke stap in een eigen proces, rapport in de datamap."""

import json
from pathlib import Path

import pytest

from cloaky.kern import meting


def test_meet_schrijft_rapport_met_alle_stappen(
    video: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLOAKY_DATAMAP", str(tmp_path))
    # Alleen de snelle stappen: het kindproces start verder dezelfde code als de echte meting
    monkeypatch.setattr(
        meting,
        "STAPPEN",
        {k: meting.STAPPEN[k] for k in ("openen", "decoderen qsv", "bewaren en laden")},
    )
    rapport = json.loads(meting.meet(video, 10).read_text(encoding="utf-8"))
    openen, qsv, opslag = rapport["stappen"]
    assert openen["detail"] == "320x240 @ 10 fps"
    assert openen["piek_mb"] > 0
    # Een stap die op deze pc niet kan, staat als fout in het rapport en stopt de rest niet
    assert "fout" in qsv or qsv["fps"] > 0
    assert "bewaren" in opslag["detail"]
