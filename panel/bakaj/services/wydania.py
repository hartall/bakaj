"""Nowe wersje BAKAJ z wydan (Releases) repozytorium GitHub. Tylko sprawdza i pobiera; instaluje aktualizacja.py, zawsze po podaniu hasla."""
import hashlib, json, os, re, sys, time, urllib.error, urllib.request

from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony

DOMYSLNE = 'hartall/bakaj'
PLIK = os.path.join(DANE, 'aktualizacja-github.json')
REPO = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}')
WERSJA = re.compile(r'\d{1,4}\.\d{1,4}\.\d{1,4}')
MAKS = 10_000_000


class _TylkoHttps(urllib.request.HTTPRedirectHandler):
    """GitHub przekierowuje pobieranie na swoj serwer plikow; na zwykle http nie wolno zejsc."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://'):
            raise urllib.error.URLError('przekierowanie bez https')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def otworz(url, maks, timeout, rodzaj):
    r = urllib.request.Request(url, headers={'User-Agent': 'bakaj', 'Accept': rodzaj})
    with urllib.request.build_opener(_TylkoHttps).open(r, timeout=timeout) as o:
        b = o.read(maks + 1)
    if len(b) > maks:
        raise Blad('Paczka jest za duża (ponad 10 MB).')
    return b


def zapisane():
    try:
        w = jsony.wczytaj(PLIK, {})
    except (OSError, ValueError):
        w = {}
    return w if isinstance(w, dict) else {}


def repo():
    r = zapisane().get('repo')
    return r if isinstance(r, str) and REPO.fullmatch(r) else DOMYSLNE


def stan():
    return dict(zapisane(), repo=repo())


def najnowsze(r):
    """Opis ostatniego wydania. Wersje probne (pre-release) i szkice GitHub pomija sam."""
    try:
        d = json.loads(otworz('https://api.github.com/repos/%s/releases/latest' % r, 2_000_000, 15, 'application/vnd.github+json'))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            raise Blad('W repozytorium %s nie ma żadnego wydania. Sprawdź, czy nazwa jest dobra, a repozytorium publiczne.' % r)
        if e.code in (403, 429):
            raise Blad('GitHub prosi o przerwę w zapytaniach. Spróbuj za godzinę.')
        raise Blad('GitHub odpowiada błędem %d. Spróbuj później.' % e.code)
    except (OSError, ValueError):
        raise Blad('Nie udało się połączyć z GitHubem. Sprawdź internet i spróbuj jeszcze raz.')
    tag = str(d.get('tag_name') or '').lstrip('v')
    plik = next((a for a in d.get('assets') or [] if a.get('name') == 'bakaj-%s.tar.gz' % tag), None)
    if not WERSJA.fullmatch(tag) or not plik:
        raise Blad('Ostatnie wydanie w repozytorium %s nie ma paczki BAKAJ.' % r)
    return {'wersja': tag, 'data': str(d.get('published_at') or '')[:10], 'opis': str(d.get('body') or '')[:8000], 'rozmiar': plik.get('size') or 0,
            'adres': str(plik.get('browser_download_url') or ''), 'skrot': str(plik.get('digest') or '')}


def sprawdz(d):
    """Zapisuje repozytorium i pyta GitHuba o ostatnie wydanie. Niczego nie pobiera."""
    r = str(d.get('repo') or repo()).strip()
    r = re.sub(r'^(?:https?://)?(?:www\.)?github\.com/|(?:\.git)?/*$', '', r)
    if not REPO.fullmatch(r):
        raise Blad('Wpisz repozytorium jako KONTO/NAZWA, np. hartall/bakaj.')
    w = najnowsze(r)
    jsony.zapisz(PLIK, {'repo': r, 'kiedy': int(time.time()), 'wydanie': w})
    return stan()


def pobierz():
    """(wersja, paczka) ostatniego wydania. Suma kontrolna z GitHuba musi sie zgadzac."""
    r = repo()
    w = najnowsze(r)
    if not w['adres'].startswith('https://github.com/%s/releases/download/' % r) and not w['adres'].lower().startswith('https://github.com/%s/releases/download/' % r.lower()):
        raise Blad('Ostatnie wydanie w repozytorium %s nie ma paczki BAKAJ.' % r)
    if not re.fullmatch('sha256:[0-9a-f]{64}', w['skrot']):
        raise Blad('GitHub nie podał sumy kontrolnej paczki. Nic nie zmieniono.')
    try:
        b = otworz(w['adres'], MAKS, 120, 'application/octet-stream')
    except OSError as e:
        print('wydania: %r' % e, file=sys.stderr, flush=True)
        raise Blad('Nie udało się pobrać paczki z GitHuba. Spróbuj jeszcze raz.')
    if hashlib.sha256(b).hexdigest() != w['skrot'][7:]:
        raise Blad('Pobrana paczka jest uszkodzona albo zmieniona. Nic nie zmieniono.')
    return w['wersja'], b
