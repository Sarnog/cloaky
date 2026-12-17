"""Een pijplijnstap op een eigen thread levert alles in volgorde en stopt netjes."""

import threading
from collections.abc import Iterator

import pytest

from cloaky.kern.draad import vooruit_lezen


def test_levert_alle_items_in_volgorde() -> None:
    with vooruit_lezen(iter(range(50)), 3) as items:
        assert list(items) == list(range(50))


def test_fout_in_de_bron_komt_bij_de_lezer_terug() -> None:
    def bron() -> Iterator[int]:
        yield 1
        raise ValueError("stuk")

    with vooruit_lezen(bron(), 2) as items, pytest.raises(ValueError, match="stuk"):
        list(items)


def test_verlaten_stopt_de_thread_ook_met_een_volle_wachtrij() -> None:
    voor = threading.active_count()
    with vooruit_lezen(iter(range(10**6)), 2) as items:
        assert next(items) == 0
    assert threading.active_count() == voor
