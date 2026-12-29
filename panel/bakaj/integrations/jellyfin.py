"""Polaczenie z Jellyfinem, wspolne dla przegladarki (jf.py) i telewizora (telewizor.py).

Token z Quick Connect jest tylko na serwerze i nie trafia do kopii panelu.
"""
import contextvars, http.client, json, os, re, secrets, threading, urllib.parse
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import TAJNE
from bakaj.storage import jsony

ADRES, PORT = '127.0.0.1', 8096
PLIK = os.path.join(TAJNE, 'jellyfin.token')
SEK = 10_000_000  # Jellyfin liczy czas w dziesiatych czesciach mikrosekundy
ID = r'[0-9a-fA-F]{8}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{4}-?[0-9a-fA-F]{12}'
blokada = threading.Lock()
_profil = contextvars.ContextVar('profil', default=None)  # konto profilu z telewizora (profile_tv.py); None to konto glowne


class Brak(Blad):
    """Jellyfin nie zna tego, o co pytamy (404)."""


# ---------- konto ----------
def zapisane():
    """{urzadzenie, token, uzytkownik}; bez tokenu, gdy panel nie jest polaczony."""
    try:
        with open(PLIK, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def jako(p):
    """Nastepne zapytania w tym watku ida z konta p: {urzadzenie, token, uzytkownik}; None to konto glowne."""
    _profil.set(p)


def profil():
    return _profil.get()


def urzadzenie():
    if profil():
        return profil()
    with blokada:
        d = zapisane()
        if not d.get('urzadzenie'):
            d['urzadzenie'] = 'bakaj-' + secrets.token_hex(8)
            jsony.zapisz_tajne(PLIK, d)
        return d


def zapamietaj(token, uzytkownik):
    with blokada:
        jsony.zapisz_tajne(PLIK, {**zapisane(), 'token': token, 'uzytkownik': uzytkownik})


def konto():
    d = profil() or zapisane()
    if not d.get('token'):
        raise Blad('Połącz BAKAJ z Jellyfinem.')
    return d['uzytkownik']


# ---------- zapytania ----------
def naglowek():
    d = urzadzenie()
    n = 'MediaBrowser Client="BAKAJ", Device="BAKAJ", DeviceId="%s", Version="1.41"' % d['urzadzenie']
    return n + (', Token="%s"' % d['token'] if d.get('token') else '')


def api(metoda, sciezka, dane=None, timeout=20, **q):
    q = {k: v for k, v in q.items() if v is not None}
    c = http.client.HTTPConnection(ADRES, PORT, timeout=timeout)
    try:
        c.request(metoda, sciezka + ('?' + urllib.parse.urlencode(q) if q else ''), None if dane is None else json.dumps(dane),
                  {'Authorization': naglowek(), 'Accept': 'application/json', 'Content-Type': 'application/json'})
        r = c.getresponse()
        b = r.read()
    except (OSError, http.client.HTTPException):
        raise Blad('Jellyfin nie odpowiada.')
    finally:
        c.close()
    if r.status == 401:
        raise Blad('Połącz BAKAJ z Jellyfinem.')
    if r.status == 404:
        raise Brak('Konto Jellyfina połączone z BAKAJ nie ma dostępu do tego tytułu.')
    if r.status >= 400:
        raise Blad('Jellyfin zgłosił błąd (%d).' % r.status)
    try:
        return json.loads(b) if b else {}
    except ValueError:
        return {}


# ---------- dane od przegladarki ----------
def ident(d, k='id'):
    v = str(d.get(k, ''))
    if not re.fullmatch(ID, v):
        raise Blad('Nieprawidłowe dane.')
    return v.replace('-', '').lower()


def nr_sciezki(d, k):
    v = d.get(k)
    if v is None:
        return None
    if type(v) is not int or not -1 <= v < 1000:
        raise Blad('Nieprawidłowe dane.')
    return v


def pozycja(d):
    """Sekundy od przegladarki jako czas Jellyfina."""
    v = d.get('pozycja') or 0
    if type(v) not in (int, float) or not 0 <= v < 1e6:
        raise Blad('Nieprawidłowe dane.')
    return int(v * SEK)


# ---------- dane od Jellyfina ----------
def sekundy(t):
    return round((t or 0) / SEK, 1)


def widz(x):
    u = x.get('UserData') or {}
    return {'ulubiony': bool(u.get('IsFavorite')), 'obejrzany': bool(u.get('Played')), 'pozycja': sekundy(u.get('PlaybackPositionTicks'))}
