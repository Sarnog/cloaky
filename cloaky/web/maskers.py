"""Wat de pagina met maskers kan doen: nieuw, een sleutelframe erbij, bereik, naam, verwijderen."""

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from cloaky.kern.masker import Masker, Punt, Vorm

# Het aantal hoekpunten van een ellips of rechthoek; een veelhoek heeft er minstens 3
TWEE_PUNTEN = 2


def _punten(vorm: Vorm, ruw: Any) -> tuple[Punt, ...]:
    """De hoekpunten uit JSON; ValueError als ze niet bij de vorm passen."""
    punten = tuple((float(x), float(y)) for x, y in ruw)
    if len(punten) < 3 if vorm is Vorm.VEELHOEK else len(punten) != TWEE_PUNTEN:
        raise ValueError("verkeerd aantal punten")
    return punten


def _frame(data: dict[str, Any], aantal: int) -> int:
    frame = int(data["frame"])
    if not 0 <= frame < aantal:
        raise ValueError("frame buiten de video")
    return frame


def _nieuw(maskers: list[Masker], data: dict[str, Any], aantal: int) -> list[Masker]:
    vorm, frame = Vorm(data["vorm"]), _frame(data, aantal)
    return [*maskers, Masker(vorm, {frame: _punten(vorm, data["punten"])}, frame, aantal - 1)]


def _op(wijzig: Callable[[Masker, dict[str, Any], int], Masker]) -> Callable[..., list[Masker]]:
    """Maakt van een aanpassing van één masker (`data["index"]`) een actie op de hele lijst."""

    def actie(maskers: list[Masker], data: dict[str, Any], aantal: int) -> list[Masker]:
        index = int(data["index"])
        if not 0 <= index < len(maskers):
            raise ValueError("onbekend masker")
        return [wijzig(m, data, aantal) if n == index else m for n, m in enumerate(maskers)]

    return actie


def _sleutel(m: Masker, data: dict[str, Any], aantal: int) -> Masker:
    return m.met_sleutel(_frame(data, aantal), _punten(m.vorm, data["punten"]))


def _bereik(m: Masker, data: dict[str, Any], aantal: int) -> Masker:
    """Laat het masker op dit frame beginnen (`begin`) of eindigen; het andere uiteinde volgt."""
    nu = _frame(data, aantal)
    if data["begin"]:
        return replace(m, van=nu, tot=max(m.tot, nu))
    return replace(m, tot=nu, van=min(m.van, nu))


def _eigenschappen(m: Masker, data: dict[str, Any], _: int) -> Masker:
    return replace(
        m,
        naam=str(data.get("naam", m.naam)).strip(),
        blurren=bool(data.get("blurren", m.blurren)),
    )


def _verwijder(maskers: list[Masker], data: dict[str, Any], _: int) -> list[Masker]:
    index = int(data["index"])
    if not 0 <= index < len(maskers):
        raise ValueError("onbekend masker")
    return [m for n, m in enumerate(maskers) if n != index]


# Elke actie krijgt de lijst maskers, de gegevens van de pagina en het aantal frames
ACTIES: dict[str, Callable[[list[Masker], dict[str, Any], int], list[Masker]]] = {
    "nieuw": _nieuw,
    "sleutel": _op(_sleutel),
    "bereik": _op(_bereik),
    "wijzig": _op(_eigenschappen),
    "verwijder": _verwijder,
}
