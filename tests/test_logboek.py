"""Het lokale logboek: bestanden, crashlog en vastleggen van fouten."""

import faulthandler
import logging
from pathlib import Path

import pytest

from cloaky.kern import logboek


def test_logboek_schrijft_naar_lokale_map(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    handlers = logging.getLogger().handlers[:]
    try:
        logboek.start_logboek()
        logging.info("proef")
        for h in logging.getLogger().handlers:
            h.flush()
        assert "proef" in (tmp_path / "Cloaky" / "logs" / logboek.LOG).read_text(encoding="utf-8")
        assert (tmp_path / "Cloaky" / "logs" / logboek.CRASH).exists()
    finally:
        faulthandler.disable()
        logging.getLogger().handlers[:] = handlers


def test_te_grote_crashlog_wordt_geroteerd(tmp_path: Path) -> None:
    pad = tmp_path / logboek.CRASH
    pad.write_bytes(b"x" * (logboek.MAX_BYTES + 1))
    logboek._roteer_crashlog(pad)
    assert not pad.exists()
    assert (tmp_path / "crash.log.1").exists()
