"""Ongedaan maken en opnieuw: de toestanden van wat je kunt bewerken aan één video of camera."""

from dataclasses import dataclass, field
from typing import Protocol

from cloaky.kern.blur import Modus
from cloaky.kern.masker import Masker

# Zoveel stappen kun je ongedaan maken
MAX_STAPPEN = 100


class Bewerkbaar(Protocol):
    """Alles waar een toestand van is: het werk aan een camera, in de app of in de webversie."""

    afwijkend: dict[int, Modus]
    maskers: list[Masker]
    wissels: dict[int, frozenset[int]]
    namen: dict[int, str]


@dataclass(frozen=True)
class Toestand:
    """Wat je kunt bewerken van één camera, voor ongedaan maken en opnieuw."""

    afwijkend: dict[int, Modus]
    maskers: tuple[Masker, ...]
    wissels: dict[int, frozenset[int]]
    namen: dict[int, str]

    @classmethod
    def van(cls, werk: Bewerkbaar) -> "Toestand":
        return cls(dict(werk.afwijkend), tuple(werk.maskers), dict(werk.wissels), dict(werk.namen))

    def zet_op(self, werk: Bewerkbaar) -> None:
        """Zet deze toestand terug op het werk (als kopieën: de stappen blijven heel)."""
        werk.afwijkend, werk.maskers = dict(self.afwijkend), list(self.maskers)
        werk.wissels, werk.namen = dict(self.wissels), dict(self.namen)


@dataclass
class Geschiedenis:
    """De stappen van één camera en waar je nu in staat."""

    stappen: list[Toestand] = field(default_factory=list)
    positie: int = 0

    def leg_vast(self, nu: Toestand) -> None:
        """Bewaart `nu` als nieuwe stap (identiek aan de vorige: niets doen)."""
        if self.stappen and self.stappen[self.positie] == nu:
            return
        # Een nieuwe wijziging na ongedaan maken wist de stappen die nog "opnieuw" konden
        self.stappen = [*self.stappen[: self.positie + 1], nu][-MAX_STAPPEN:]
        self.positie = len(self.stappen) - 1

    def stap(self, richting: int) -> Toestand | None:
        """Ongedaan maken (-1) of opnieuw (1): de toestand om naar terug te gaan, of None."""
        if not 0 <= self.positie + richting < len(self.stappen):
            return None
        self.positie += richting
        return self.stappen[self.positie]
