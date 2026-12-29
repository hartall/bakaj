"""Jakosc interfejsu na telewizorze: Full HD (plynniej) albo 4K (ostrzej). Zmienia tryb wyjscia HDMI przez wlr-randr.

Filmy 4K graja zawsze w 4K: telewizor.py wlacza ten tryb na czas filmu. Bez zapisanego wyboru tryb ekranu zostaje taki, jaki jest.
"""
import os, re, subprocess, threading, time
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'ekran.json')
TRYBY = {'fhd': '1920x1080', '4k': '3840x2160'}
KAT = os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%d' % os.getuid()
blokada = threading.Lock()
film = False  # trwa film 4K wlaczony przy interfejsie w Full HD


def _randr(*a):
    e = {**os.environ, 'XDG_RUNTIME_DIR': KAT, 'WAYLAND_DISPLAY': os.environ.get('WAYLAND_DISPLAY') or 'wayland-0'}
    try:
        return subprocess.run(['wlr-randr', *a], env=e, capture_output=True, text=True, timeout=10, check=True).stdout
    except (OSError, subprocess.SubprocessError):
        return ''


def _czytaj():
    """Nazwa wyjscia, wlaczony tryb i to, czy telewizor ma oba tryby 60 Hz."""
    t = _randr()
    m = re.match(r'\S+', t)
    teraz = re.search(r'(\d+x\d+) px.*\bcurrent\b', t)
    return m and m[0], teraz and teraz[1], all(re.search(r'\b%s px, 60\.0' % r, t) for r in TRYBY.values())


def _wybor():
    j = jsony.wczytaj(PLIK, {}).get('jakosc')
    return j if j in TRYBY else None


def _wlacz(jakosc):
    """Zwraca True, gdy tryb ekranu naprawde sie zmienil."""
    w, teraz, oba = _czytaj()
    if not w or not oba or teraz == TRYBY[jakosc]:
        return False
    _randr('--output', w, '--mode', TRYBY[jakosc] + '@60')
    return _czytaj()[1] == TRYBY[jakosc]


def film_start(szerokosc):
    """Przed filmem 4K. True: ekran przeszedl z Full HD na 4K i po filmie trzeba wywolac film_koniec()."""
    global film
    if szerokosc <= 2000 or _wybor() != 'fhd':
        return False
    with blokada:
        film = _wlacz('4k')
        return film


def film_koniec():
    global film
    with blokada:
        film = False
        _wlacz('fhd')


def ustaw(d):
    """Bez pola jakosc tylko przywraca zapisany wybor, np. gdy telewizor po wlaczeniu sam wrocil do 4K."""
    j = d.get('jakosc')
    if j is not None and j not in TRYBY:
        raise Blad('Nieprawidłowe dane.')
    with blokada:
        if j and not film:
            w, teraz, oba = _czytaj()
            if not oba or teraz != TRYBY[j] and not _wlacz(j):
                raise Blad('Telewizor nie przełączył obrazu. Zostaje poprzednia jakość.')
            jsony.zapisz(PLIK, {'jakosc': j})
        elif _wybor() and not film:
            _wlacz(_wybor())
        _, teraz, oba = _czytaj()
    return {'dostepne': oba, 'jakosc': _wybor() or next((k for k, r in TRYBY.items() if r == teraz), None)}


def przy_starcie():
    """Po wlaczeniu Raspberry Pi czeka na pulpit i przywraca zapisany wybor."""
    for _ in range(90):
        if not _wybor():
            return
        if _czytaj()[0]:
            ustaw({})
            return
        time.sleep(2)


GET = {}
POST = {'/api/tv-ekran': ustaw}
