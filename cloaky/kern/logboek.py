"""Lokaal logboek: fouten en harde crashes (native) worden naast de app bewaard, nooit verstuurd."""

import faulthandler
import logging
import os
import sys
import threading
from logging.handlers import RotatingFileHandler
from pathlib import Path
from types import TracebackType
from typing import TextIO

MAX_BYTES = 512_000
BEWAAR = 3
LOG = "cloaky.log"
CRASH = "crash.log"

# Open houden: faulthandler schrijft bij een crash rechtstreeks naar dit bestand
_crashbestand: TextIO | None = None


def datamap() -> Path:
    """Map voor alles wat Cloaky lokaal bewaart (modelcache, instellingen, logboek).

    CLOAKY_DATAMAP wijst een andere map aan (tests, draagbaar gebruik); anders de gebruikelijke
    plek van het systeem: %LOCALAPPDATA% op Windows, ~/Library/Application Support op macOS.
    """
    if gekozen := os.environ.get("CLOAKY_DATAMAP"):
        return Path(gekozen)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Cloaky"
    return Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".cache") / "Cloaky"


def logmap() -> Path:
    return datamap() / "logs"


def start_logboek() -> None:
    """Zet het logbestand, de crashlog en het vastleggen van onverwachte fouten aan."""
    global _crashbestand
    map_ = logmap()
    map_.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        map_ / LOG, maxBytes=MAX_BYTES, backupCount=BEWAAR, encoding="utf-8"
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(threadName)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    _roteer_crashlog(map_ / CRASH)
    _crashbestand = (map_ / CRASH).open("a", encoding="utf-8")
    # Alle threads: ook een harde crash in OpenVINO, FFmpeg of Qt laat hier een stacktrace achter
    faulthandler.enable(file=_crashbestand, all_threads=True)
    sys.excepthook = _meld_fout
    threading.excepthook = lambda a: _meld_fout(a.exc_type, a.exc_value, a.exc_traceback)
    logging.info("Cloaky gestart")


def _roteer_crashlog(pad: Path) -> None:
    """Houdt het crashbestand klein: een te groot bestand gaat naar .1 (oudere vervalt)."""
    if pad.exists() and pad.stat().st_size > MAX_BYTES:
        pad.replace(pad.with_suffix(".log.1"))


def _meld_fout(
    soort: type[BaseException] | None, fout: BaseException | None, spoor: TracebackType | None
) -> None:
    if soort and fout:
        logging.critical("Onverwachte fout", exc_info=(soort, fout, spoor))
