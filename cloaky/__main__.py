"""Startpunt: `python -m cloaky` of het commando `cloaky`."""

import sys

from cloaky.kern.logboek import start_logboek


def main() -> int:
    """Zet eerst het logboek aan en start dan pas de app."""
    start_logboek()
    if sys.argv[1:2] and sys.argv[1].startswith("--meet"):
        # Meting zonder venster; niet via de GUI-imports, zodat ook Qt niet geladen wordt
        from cloaky.kern.meting import main as meet

        return meet(sys.argv[1:])
    # Pas hier laden: een crash in Qt, OpenVINO of OpenCV tijdens het laden komt dan in crash.log
    from cloaky.start import start

    return start()


if __name__ == "__main__":
    sys.exit(main())
