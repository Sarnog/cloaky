"""Wat de pc heeft: geheugen en rekenkernen, en hoeveel geheugen dit proces gebruikt."""

import ctypes
import os
import sys
from ctypes import wintypes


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
        *((naam, ctypes.c_size_t) for naam in ("a", "b", "c", "d", "e", "f", "g")),
    ]


def kernen() -> int:
    """Aantal logische processoren dat dit proces mag gebruiken."""
    return len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1


def geheugen_mb() -> int:
    """Fysiek geheugen van de pc in MB."""
    if sys.platform == "win32":
        status = _Geheugenstatus()
        status.lengte = ctypes.sizeof(status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))  # type: ignore[attr-defined]
        return status.totaal // 2**20
    return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") // 2**20


def piek_mb() -> int:
    """Hoogste geheugengebruik van dit proces tot nu toe, in MB."""
    if sys.platform == "win32":
        teller = _Procesgeheugen()
        teller.lengte = ctypes.sizeof(teller)
        proces = ctypes.windll.kernel32.GetCurrentProcess()  # type: ignore[attr-defined]
        ctypes.windll.psapi.GetProcessMemoryInfo(  # type: ignore[attr-defined]
            proces, ctypes.byref(teller), teller.lengte
        )
        return teller.piek // 2**20
    import resource

    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
