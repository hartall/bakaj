"""Bazy SQLite."""
import contextlib, sqlite3


@contextlib.contextmanager
def polaczenie(p, blok):
    """Jedna operacja na wlasnej bazie: zatwierdzana na koncu, a przy bledzie cofana."""
    with blok:
        b = sqlite3.connect(p, timeout=20)
        b.row_factory = sqlite3.Row
        try:
            with b:
                yield b
        finally:
            b.close()


def do_odczytu(p):
    """Cudza baza, np. Jellyfina: niczego nie da sie w niej zmienic. Zamyka ja ten, kto otworzyl."""
    b = sqlite3.connect('file:%s?mode=ro' % p, uri=True, timeout=10)
    b.row_factory = sqlite3.Row
    return b
