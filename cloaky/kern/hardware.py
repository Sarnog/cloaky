"""Wat de pc heeft: geheugen en rekenkernen, en hoeveel geheugen dit proces gebruikt."""

import ctypes
import os
import re
import subprocess
import sys
from ctypes import wintypes
from typing import Any, cast

# windll bestaat alleen op Windows; voor mypy op elk platform als Any
_windll: Any = cast(Any, ctypes).windll if sys.platform == "win32" else None


class _Geheugenstatus(ctypes.Structure):
    _fields_ = [
        ("lengte", wintypes.DWORD),
        ("belasting", wintypes.DWORD),
        ("totaal", ctypes.c_uint64),
        ("vrij", ctypes.c_uint64),
        ("pagina_totaal", ctypes.c_uint64),
        ("pagina_vrij", ctypes.c_uint64),
        ("virtueel_totaal", ctypes.c_uint64),
        ("virtueel_vrij", ctypes.c_uint64),
        ("uitgebreid", ctypes.c_uint64),
    ]


class _Procesgeheugen(ctypes.Structure):
    _fields_ = [
        ("lengte", wintypes.DWORD),
        ("fouten", wintypes.DWORD),
        ("piek", ctypes.c_size_t),
        ("werkset", ctypes.c_size_t),
        *((naam, ctypes.c_size_t) for naam in ("a", "b", "c", "d", "e", "f")),
    ]


def kernen() -> int:
    """Aantal logische processoren dat dit proces mag gebruiken."""
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1


def _status() -> _Geheugenstatus:
    status = _Geheugenstatus()
    status.lengte = ctypes.sizeof(status)
    _windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status


def geheugen_mb() -> int:
    """Fysiek geheugen van de pc in MB."""
    if sys.platform == "win32":
        return int(_status().totaal // 2**20)
    return int(os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2**20)


def vrij_mb() -> int:
    """Geheugen dat nu beschikbaar is zonder te wisselen, in MB."""
    if sys.platform == "win32":
        return int(_status().vrij // 2**20)
    if sys.platform == "darwin":
        return _vrij_macos(subprocess.run(["vm_stat"], capture_output=True, text=True).stdout)
    with open("/proc/meminfo", encoding="ascii") as bestand:
        regels = dict(regel.split(":", 1) for regel in bestand)
    return int(regels["MemAvailable"].split()[0]) // 1024


def _vrij_macos(vm_stat: str) -> int:
    """Uitvoer van `vm_stat` naar MB direct beschikbaar: vrije, inactieve en speculatieve pagina's
    (macOS houdt geheugen graag als cache vast, maar geeft het meteen terug)."""
    pagina = int(re.findall(r"page size of (\d+) bytes", vm_stat)[0])
    paginas = sum(
        int(n) for n in re.findall(r"Pages (?:free|inactive|speculative):\s+(\d+)", vm_stat)
    )
    return paginas * pagina // 2**20


def frames_in_budget(framebytes: int, deel: int, minimum: int, maximum: int) -> int:
    """Hoeveel frames van `framebytes` in 1/`deel` van het geheugen passen, tussen de grenzen.

    Wachtrijen tussen de stappen van de pijplijn zijn zo bij een 8K-video op een pc met weinig
    geheugen ondieper (geen swap of crash), en op een ruime pc blijven ze op hun maximum. Het
    budget telt ook het nu vrije geheugen mee (een derde ervan): andere programma's gebruiken
    ook RAM.
    """
    budget = min(geheugen_mb() // deel, vrij_mb() // 3) * 2**20
    return max(minimum, min(maximum, budget // framebytes))


def piek_mb() -> int:
    """Hoogste geheugengebruik van dit proces tot nu toe, in MB."""
    if sys.platform == "win32":
        teller = _Procesgeheugen()
        teller.lengte = ctypes.sizeof(teller)
        # Zonder deze typen wordt de 64-bit proceshandle als 32-bit getal doorgegeven
        _windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        meet = _windll.psapi.GetProcessMemoryInfo
        meet.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if not meet(_windll.kernel32.GetCurrentProcess(), ctypes.byref(teller), teller.lengte):
            raise OSError(ctypes.get_last_error())
        return int(teller.piek // 2**20)
    import resource

    # ru_maxrss is op macOS in bytes, op Linux in kB
    eenheid = 2**20 if sys.platform == "darwin" else 1024
    return int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // eenheid)
