"""Stan polaczen z innymi programami i serwisami: pasek na gorze strony i Ustawienia -> Integracje (API).

Kazde sprawdzenie zwraca (stan, tekst): 'ok' dziala, 'brak' nieskonfigurowane, 'blad' skonfigurowane, ale nie dziala.
Sprawdzenia ida w tle i sa pamietane, bo czesc serwisow ma limity zapytan. Zmiana klucza lub konta od razu uniewaznia wynik.
Nowa integracja to funkcja, wpis w BADANIA i opis w web/desktop/js/integracje.js.
"""
import os, re, sys, threading, time
import bazy, kino, nazwij, wtyczki
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.integrations import jellyfin
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'integracje.json')  # {'pasek': {id: czy pokazywac}, 'powitanie': False po zamknieciu okna pierwszego uruchomienia}
SPRZET = ('wtyczki',)  # nie kazdy to ma, wiec na pasku jest dopiero po skonfigurowaniu
GODZ = 3600
blok = threading.RLock()
wyniki = {}   # id -> {stan, tekst, kiedy, znak}
trwa = set()


# ---------- sprawdzenia ----------
def _qbittorrent(qb):
    return 'ok', 'Działa, wersja %s.' % qb('app/version').strip().lstrip('v')


def _jellyfin(qb):
    polaczony = jellyfin.zapisane().get('token')
    try:
        jellyfin.api('GET', '/System/Info/Public', timeout=6)
        if polaczony:
            return 'ok', 'Połączono z kontem %s.' % jellyfin.api('GET', '/Users/Me', timeout=8).get('Name', '')
    except Blad as e:
        if 'Połącz' not in str(e):
            raise
        return 'brak', 'Połączenie z Jellyfinem zostało cofnięte. Połącz ponownie.'
    return 'brak', 'Jellyfin działa, ale BAKAJ nie jest z nim połączony.'


def _tmdb(qb):
    try:
        nazwij.api('/configuration')
    except nazwij.Niepewne as e:
        if 'klucza' in str(e):
            return 'brak', 'Brakuje klucza TMDB.'
        return 'blad', 'TMDB nie przyjmuje klucza.' if '401' in str(e) else 'TMDB teraz nie odpowiada.'
    return 'ok', 'Klucz działa.'


def _ex(qb):
    ex = kino.kino_ex
    if not ex.CONFIG.is_file():
        return 'brak', 'Nie zapisano sesji Ex-Torrenty.'
    try:
        ex.ExTorrenty(*jsony.wczytaj(str(ex.CONFIG))).search('ubuntu', per_page=1)
    except ex.APIError as e:
        if e.status == 429:  # serwis poznal sesje, tylko prosi o przerwe
            return 'ok', 'Sesja zapisana. Ex-Torrenty prosi o przerwę w zapytaniach.'
        return 'blad', 'Ex-Torrenty nie przyjmuje sesji. Wklej nowe dane.' if e.status in (401, 403) else 'Ex-Torrenty odpowiada błędem %d.' % e.status
    except (TypeError, ValueError):
        return 'blad', 'Zapisana sesja jest uszkodzona. Wklej nowe dane.'
    except Exception:
        return 'blad', 'Ex-Torrenty teraz nie odpowiada.'
    return 'ok', 'Sesja działa.'


def _baza(i):
    def f(qb):
        u = bazy.konfig().get(i)
        if u is None:
            return 'brak', 'Wyłączona.'
        try:
            bazy.pobierz(i, u, *bazy.PROBA)
        except Blad as e:
            return 'blad', 'Nie działa: %s.' % e
        return 'ok', 'Działa.'
    return f


def _wtyczki(qb):
    l = [(w['nazwa'], wtyczki.odczyty.get(w['id'])) for w in wtyczki.dane()['wtyczki']]
    if not l:
        return 'brak', 'Nie dodano żadnej wtyczki.'
    if any(o is None for _, o in l):  # tuz po starcie albo zapisie
        return 'czeka', ''
    zle = [n for n, o in l if not o['ok']]
    return ('blad', 'Nie odpowiada: %s.' % ', '.join(zle)) if zle else ('ok', 'Działa, wtyczki: %d.' % len(l))


def _plik(p):
    def f():
        try:
            s = os.stat(p)
            return s.st_mtime_ns, s.st_size
        except OSError:
            return None
    return f


# id -> (sprawdzenie, jak dlugo pamietac dobry wynik, jak dlugo zly, po czym poznac zmiane ustawien)
BADANIA = {'qbittorrent': (_qbittorrent, 60, 30, None),
           'jellyfin': (_jellyfin, 60, 30, _plik(jellyfin.PLIK)),
           'tmdb': (_tmdb, 600, 60, _plik(nazwij.KEY)),
           'ex': (_ex, 6 * GODZ, GODZ // 2, lambda: _plik(str(kino.kino_ex.CONFIG))()),
           'omdb': (_baza('omdb'), 12 * GODZ, GODZ, lambda: bazy.konfig().get('omdb')),
           'motn': (_baza('motn'), 24 * GODZ, 6 * GODZ, lambda: bazy.konfig().get('motn')),  # 1000 zapytan na miesiac
           'wikidata': (_baza('wikidata'), 6 * GODZ, GODZ // 2, lambda: bazy.konfig().get('wikidata')),
           'wtyczki': (_wtyczki, 5, 5, None)}
OSZCZEDNIE = {'ex', 'omdb', 'motn'}  # „Sprawdz teraz” najwyzej raz na minute


def _znak(i):
    f = BADANIA[i][3]
    return f() if f else None


def _sprawdz(i, qb):
    znak, t = _znak(i), time.time()
    try:
        stan_, tekst = BADANIA[i][0](qb)
    except Blad as e:
        stan_, tekst = 'blad', str(e)
    except Exception as e:  # tylko rodzaj bledu: tresc moze zawierac klucz
        print('integracje: %s: %s' % (i, type(e).__name__), file=sys.stderr, flush=True)
        stan_, tekst = 'blad', 'Nie udało się sprawdzić połączenia.'
    with blok:
        wyniki[i] = {'stan': stan_, 'tekst': tekst, 'kiedy': t, 'znak': znak}
        trwa.discard(i)


def _uruchom(i, qb):
    with blok:
        if i in trwa:
            return
        trwa.add(i)
    threading.Thread(target=_sprawdz, args=(i, qb), name='integracja-' + i, daemon=True).start()


# ---------- strona ----------
def stan(qb):
    zapisane, w = jsony.wczytaj(PLIK, {}), []
    pasek = zapisane.get('pasek', {})
    for i, (_, dobry, zly, _) in BADANIA.items():
        x = wyniki.get(i)
        if x and x['znak'] != _znak(i):
            x = None
        if not x or time.time() - x['kiedy'] > (dobry if x['stan'] == 'ok' else zly):
            _uruchom(i, qb)
        s = x['stan'] if x else 'czeka'
        w.append({'id': i, 'stan': s, 'tekst': x['tekst'] if x else '', 'kiedy': int(x['kiedy']) if x else None,
                  'pasek': pasek.get(i, i not in SPRZET or s in ('ok', 'blad'))})
    return {'integracje': w, 'trwa': bool(trwa), 'powitanie': zapisane.get('powitanie', True)}


def sprawdz(qb, d):
    for i in BADANIA:
        x = wyniki.get(i)
        if not x or x['znak'] != _znak(i) or time.time() - x['kiedy'] > (60 if i in OSZCZEDNIE else 3):
            _uruchom(i, qb)
    return True


def pokazuj(d):
    if d.get('id') not in BADANIA or not isinstance(d.get('tak'), bool):
        raise Blad('Nieprawidłowe dane.')
    _zapisz(lambda x: x.update(pasek={**x.get('pasek', {}), d['id']: d['tak']}))
    return 'Zapisano.'


def powitanie(d):
    """Okno pierwszego uruchomienia zostalo zamkniete i nie ma juz wyskakiwac."""
    _zapisz(lambda x: x.update(powitanie=False))
    return True


def _zapisz(zmien):
    with blok:
        x = jsony.wczytaj(PLIK, {})
        zmien(x)
        os.makedirs(DANE, mode=0o700, exist_ok=True)
        jsony.zapisz(PLIK, x)


def klucz_tmdb(d):
    """Sprawdza klucz w TMDB i dopiero wtedy zapisuje. Pliku uzywaja tez inne moduly, wiec zostaje w tym samym miejscu."""
    k = str(d.get('klucz') or '').strip()
    if k.startswith('eyJ'):
        raise Blad('To jest długi token. Skopiuj ze strony TMDB krótszy klucz API, który ma 32 znaki.')
    if not re.fullmatch(r'[0-9a-fA-F]{32}', k):
        raise Blad('Klucz API z TMDB ma 32 znaki: cyfry i litery od a do f.')
    try:
        nazwij.api('/configuration', api_key=k)
    except nazwij.Niepewne as e:
        raise Blad('TMDB nie przyjmuje tego klucza. Skopiuj go jeszcze raz.' if '401' in str(e) else 'TMDB teraz nie odpowiada. Klucza nie zapisano.')
    try:
        prawa = os.stat(nazwij.KEY).st_mode & 0o777
    except OSError:
        prawa = 0o600
    tmp = nazwij.KEY + '.tmp'
    with blok:
        if os.path.exists(tmp):
            os.remove(tmp)
        with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='ascii') as f:
            f.write(k + '\n')
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp, prawa)
        os.replace(tmp, nazwij.KEY)
    return 'Klucz działa i jest zapisany.'


POST = {'/api/integracje-pasek': pokazuj, '/api/powitanie': powitanie, '/api/tmdb-klucz': klucz_tmdb}
