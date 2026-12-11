"""Soortkeuze: per soort (kentekens, fietsen, ...) aan- of uitzetten of gezocht en geblurd."""

from PySide6.QtCore import Signal, SignalInstance
from PySide6.QtWidgets import QCheckBox, QVBoxLayout, QWidget

from cloaky import teksten
from cloaky.kern.typen import Soort

# Soorten naast personen, in de volgorde van de lijst; personen worden altijd gezocht
KEUZES = tuple(s for s in Soort if s is not Soort.PERSOON)
# Wat standaard aan staat
STANDAARD = frozenset({Soort.KENTEKEN})


class Soortkeuze(QWidget):
    """Een vinkje per soort; elke soort is los van de andere in te stellen."""

    gewijzigd: SignalInstance = Signal()  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        lijn = QVBoxLayout(self)
        lijn.setContentsMargins(0, 0, 0, 0)
        self._vinkjes: dict[Soort, QCheckBox] = {}
        for soort in KEUZES:
            vink = QCheckBox(teksten.SOORT_KEUZE[soort.name])
            vink.setToolTip(teksten.TIP_SOORT)
            vink.setChecked(soort in STANDAARD)
            vink.toggled.connect(self.gewijzigd)
            self._vinkjes[soort] = vink
            lijn.addWidget(vink)

    def aan(self) -> frozenset[Soort]:
        """De soorten die zijn aangevinkt, personen altijd inbegrepen."""
        return frozenset({Soort.PERSOON, *(s for s, v in self._vinkjes.items() if v.isChecked())})

    def blurren(self) -> dict[Soort, bool]:
        """Per soort of ze geblurd worden (voor de Blurkeuze)."""
        return {s: v.isChecked() for s, v in self._vinkjes.items()}

    def zet(self, soorten: frozenset[Soort]) -> None:
        """Vinkt precies deze soorten aan (bij het openen van een project)."""
        for soort, vink in self._vinkjes.items():
            vink.setChecked(soort in soorten)
