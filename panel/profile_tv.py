"""Profile na telewizorze: konta z Jellyfina. Administrator Jellyfina ma cala aplikacje, inne konto tylko biblioteke, ktora widzi w Jellyfinie.

Dotyczy wylacznie telewizora (adres 127.0.0.1); telefon i komputer zawsze uzywaja konta polaczonego z BAKAJ (glownego).
Ograniczenia pilnuje serwer (trasy.DZIECKO), a strona tylko ukrywa przyciski. Token profilu wystawia Jellyfin przez Quick Connect
zatwierdzony przez konto glowne, wiec panel nie zna hasel. Z profilu ograniczonego do pelnego przechodzi sie PIN-em BAKAJ.
"""
import hashlib, os, re, secrets, threading, time
import biblioteka as filmy
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE, TAJNE
from bakaj.integrations import jellyfin
from bakaj.integrations.jellyfin import api, ident
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'profil-tv.stan')
TOKENY = os.path.join(TAJNE, 'jellyfin-profile.token')
PIN = os.path.join(TAJNE, 'profil-pin.json')
PROBY, PRZERWA = 5, 60
blokada = threading.Lock()
pomylki = {'ile': 0, 'do': 0.0}


# ---------- wybrany profil ----------
def wybrany():
    """{id, nazwa, pelny, obraz} albo None, gdy dziala konto glowne."""
    d = jsony.wczytaj(PLIK, {})
    return d if d.get('id') and d['id'] != jellyfin.zapisane().get('uzytkownik', '').replace('-', '') else None


def ograniczony():
    w = wybrany()
    return bool(w and w.get('pelny') is not True)


def wlacz():
    """Zapytania do Jellyfina w tym zadaniu ida z konta wybranego profilu."""
    w = wybrany()
    jellyfin.jako(jsony.wczytaj(TOKENY, {}).get(w['id']) or {'urzadzenie': _urzadzenie(w['id']), 'uzytkownik': w['id']} if w else None)


# ---------- konta z Jellyfina ----------
def _konta():
    jellyfin.jako(None)
    glowne = jellyfin.konto().replace('-', '')
    try:
        l = api('GET', '/Users')
    except Blad as e:
        raise Blad('Konto Jellyfina połączone z BAKAJ musi być administratorem, żeby pokazać profile.') if '(403)' in str(e) else e
    w = []
    for u in l:
        p, i = u.get('Policy') or {}, u['Id'].replace('-', '')
        if i == glowne or not (p.get('IsDisabled') or p.get('IsHidden')):
            w.append({'id': i, 'nazwa': u.get('Name', ''), 'pelny': p.get('IsAdministrator') is True, 'obraz': bool(u.get('PrimaryImageTag'))})
    return sorted(w, key=lambda u: (u['id'] != glowne, not u['pelny'], u['nazwa'].lower())), glowne


def _urzadzenie(i):
    jellyfin.jako(None)
    return jellyfin.urzadzenie()['urzadzenie'] + '-' + i[:8]  # osobne, bo Jellyfin wylogowuje poprzednie konto z tego samego urzadzenia


def _polacz(i):
    """Wlasny token profilu: panel prosi o kod Quick Connect i zatwierdza go kontem glownym dla konta i."""
    t = jsony.wczytaj(TOKENY, {})
    if t.get(i):
        jellyfin.jako(t[i])
        try:
            api('GET', '/Users/Me', timeout=8)
            return
        except Blad as e:
            if 'Połącz' not in str(e):
                raise
    p = {'urzadzenie': _urzadzenie(i)}
    jellyfin.jako(p)
    r = api('POST', '/QuickConnect/Initiate')
    jellyfin.jako(None)
    api('POST', '/QuickConnect/Authorize', code=r['Code'], userId=i)
    jellyfin.jako(p)
    r = api('POST', '/Users/AuthenticateWithQuickConnect', {'Secret': r['Secret']})
    if r['User']['Id'].replace('-', '') != i:
        raise Blad('Jellyfin nie przełączył profilu.')
    t[i] = {**p, 'token': r['AccessToken'], 'uzytkownik': i}
    jsony.zapisz_tajne(TOKENY, t)


# ---------- PIN ----------
def _skrot(pin, sol):
    return hashlib.pbkdf2_hmac('sha256', pin.encode(), bytes.fromhex(sol), 200_000).hex()


def pin_jest():
    return os.path.exists(PIN)


def ustaw_pin(d):
    """Bez pinu w danych tylko mowi, czy PIN jest ustawiony. Profil ograniczony nie ma dostepu do tego adresu."""
    if 'pin' in d:
        pin = d['pin']
        if not isinstance(pin, str) or not re.fullmatch('[0-9]{4}', pin):
            raise Blad('PIN ma mieć 4 cyfry.')
        sol = secrets.token_hex(16)
        jsony.zapisz_tajne(PIN, {'sol': sol, 'skrot': _skrot(pin, sol)})
        pomylki.update(ile=0, do=0.0)
    return {'pin': pin_jest()}


def _sprawdz_pin(pin):
    if not pin_jest():
        raise Blad('Najpierw ustaw PIN w Ustawieniach na komputerze.')
    if time.monotonic() < pomylki['do']:
        raise Blad('Za dużo prób. Spróbuj za minutę.')
    z = jsony.wczytaj(PIN)
    if not isinstance(pin, str) or not secrets.compare_digest(_skrot(pin, z['sol']), z['skrot']):
        pomylki['ile'] += 1
        if pomylki['ile'] >= PROBY:
            pomylki.update(ile=0, do=time.monotonic() + PRZERWA)
        raise Blad('Zły PIN.')
    pomylki['ile'] = 0


# ---------- strona ----------
def stan(d):
    """Szybka odpowiedz na start strony, bez pytania Jellyfina."""
    w = wybrany()
    return {'czynny': {k: w.get(k) for k in ('id', 'nazwa', 'pelny', 'obraz')} if w else None, 'ograniczony': ograniczony()}


def lista(d):
    l, glowne = _konta()
    w = wybrany()
    with blokada:
        u = next((u for u in l if w and u['id'] == w['id']), None)
        if u and u != w:
            jsony.zapisz(PLIK, u)  # w Jellyfinie zmieniono nazwe albo uprawnienia
    return {'profile': l, 'czynny': w['id'] if w else glowne, 'pin': pin_jest(), 'ograniczony': ograniczony()}


def wybierz(d):
    i = ident(d)
    l, glowne = _konta()
    u = next((u for u in l if u['id'] == i), None)
    if not u:
        raise Blad('Nie ma takiego profilu w Jellyfinie.')
    pelny = u['pelny'] or i == glowne
    with blokada:
        if pelny and ograniczony():
            _sprawdz_pin(d.get('pin'))
        if not pelny and not pin_jest():
            raise Blad('Najpierw ustaw PIN.')
        if i != glowne:
            _polacz(i)
        jsony.zapisz(PLIK, {**u, 'pelny': pelny})
    return stan({})


def biblioteka():
    """Biblioteka panelu; na profilu innym niz glowny tylko tytuly, ktore to konto widzi w Jellyfinie."""
    d = filmy.stan()
    if not jellyfin.profil():
        return d
    widzi = {x['Id'].replace('-', '') for x in api('GET', '/Items', userId=jellyfin.konto(), recursive='true', includeItemTypes='Movie,Series', enableImages='false',
                                                  enableUserData='false').get('Items', [])}
    return {**d, 'filmy': [f for f in d['filmy'] if f.get('id') in widzi], 'seriale': [f for f in d['seriale'] if f.get('id') in widzi], 'foldery': [], 'duplikaty': []}


GET = {'/api/biblioteka': biblioteka}
POST = {'/api/tv-profil': stan, '/api/tv-profile': lista, '/api/tv-profil-wybierz': wybierz, '/api/tv-pin': ustaw_pin}
