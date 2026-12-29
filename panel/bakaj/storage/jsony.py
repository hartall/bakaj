"""Pliki JSON. Zapis idzie przez plik tymczasowy, wiec awaria zasilania nie zostawia polowy pliku."""
import json, os


def wczytaj(p, brak=None):
    """Tresc pliku. Gdy go nie ma, zwraca brak, a bez podanego brak zglasza blad."""
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        if brak is None:
            raise
        return brak


def _zapisz(f, dane):
    json.dump(dane, f, ensure_ascii=False, indent=1)
    f.flush()
    os.fsync(f.fileno())


def zapisz(p, dane):
    tmp = p + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        _zapisz(f, dane)
    os.replace(tmp, p)


def zapisz_tajne(p, dane):
    """Dla kluczy i hasel: plik od poczatku moze czytac tylko wlasciciel."""
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    tmp = p + '.tmp'
    if os.path.exists(tmp):
        os.remove(tmp)
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as f:
        _zapisz(f, dane)
    os.replace(tmp, p)
