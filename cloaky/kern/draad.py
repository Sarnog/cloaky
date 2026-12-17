"""Een stap van een pijplijn op een eigen thread, zodat die overlapt met de stap erna."""

import queue
import threading
from collections.abc import Iterator
from contextlib import contextmanager


@contextmanager
def vooruit_lezen[T](bron: Iterator[T], diepte: int) -> Iterator[Iterator[T]]:
    """Levert de items van `bron`, die op een eigen thread tot `diepte` items vooruit loopt.

    Zo overlappen de stappen van een pijplijn (decoderen, blurren, coderen) in plaats van op
    elkaar te wachten; de meeste zware stukken (FFmpeg, OpenCV, numpy) geven de GIL vrij. Een fout
    in `bron` komt bij de lezer terug. Bij verlaten van het blok stopt de thread eerst, zodat wat
    de bron gebruikt (een geopend videobestand) veilig gesloten kan worden.
    """
    wachtrij: queue.Queue[T | BaseException | None] = queue.Queue(diepte)
    stop = threading.Event()

    def plaats(item: T | BaseException | None) -> None:
        # Met time-out, zodat de thread niet blijft hangen als niemand meer meeleest
        while not stop.is_set():
            try:
                wachtrij.put(item, timeout=0.1)
                return
            except queue.Full:
                continue

    def vul() -> None:
        try:
            for item in bron:
                # Bij annuleren niet de rest van de bron nog verwerken
                if stop.is_set():
                    return
                plaats(item)
            plaats(None)
        except BaseException as fout:
            plaats(fout)

    def lees() -> Iterator[T]:
        while (item := wachtrij.get()) is not None:
            if isinstance(item, BaseException):
                raise item
            yield item

    draad = threading.Thread(target=vul, daemon=True)
    draad.start()
    try:
        yield lees()
    finally:
        stop.set()
        draad.join()
