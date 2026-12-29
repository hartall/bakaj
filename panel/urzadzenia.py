"""Zapamietane logowanie. Przegladarka trzyma losowy klucz w ciasteczku, serwer tylko jego skrot.

Dane do qBittorrenta sa zaszyfrowane kluczem z ciasteczka, wiec sam plik z dysku nic nie zdradza.
"""
import base64, hashlib, hmac, json, os, re, secrets, threading, time
from cryptography.fernet import Fernet, InvalidToken
from bakaj.core.sciezki import TAJNE
from bakaj.storage import jsony

PLIK = os.path.join(TAJNE, 'urzadzenia.json')
DNI = 30
MAKS = 30
CIASTKO = 'panel_pamiec'
blok = threading.RLock()
zywe = {}  # id: (polaczenie z qBittorrentem, do kiedy bez ponownego sprawdzania hasla albo None)


def wczytaj():
    try:
        with open(PLIK, encoding='utf-8') as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if v['ostatnio'] > time.time() - DNI * 86400}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def zapisz(d):
    jsony.zapisz_tajne(PLIK, d)


def skrot(klucz):
    return hashlib.sha256(b'panel-skrot:' + klucz.encode()).hexdigest()


def szyfr(klucz):
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(b'panel-szyfr:' + klucz.encode()).digest()))


def nazwa(ua):
    p = next((n for w, n in (('Edg', 'Edge'), ('OPR/', 'Opera'), ('Firefox', 'Firefox'), ('SamsungBrowser', 'Samsung Internet'),
                             ('Chrome', 'Chrome'), ('Safari', 'Safari')) if w in ua), 'Przeglądarka')
    s = next((n for w, n in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Windows', 'Windows'),
                             ('Macintosh', 'Mac'), ('Linux', 'Linux')) if w in ua), '')
    return p + (', ' + s if s else '')


def ciastko(wartosc, sekundy=DNI * 86400):
    return '%s=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d' % (CIASTKO, wartosc, sekundy)


def dodaj(login, haslo, ua, ip, qb):
    """Zwraca wartosc ciasteczka."""
    ident, klucz, teraz = secrets.token_hex(8), secrets.token_urlsafe(32), time.time()
    with blok:
        d = wczytaj()
        for k in sorted(d, key=lambda k: d[k]['ostatnio'])[:max(0, len(d) - MAKS + 1)]:
            d.pop(k)
        d[ident] = {'skrot': skrot(klucz), 'dane': szyfr(klucz).encrypt(json.dumps([login, haslo]).encode()).decode(),
                    'nazwa': nazwa(ua), 'ip': ip, 'dodane': teraz, 'ostatnio': teraz}
        zapisz(d)
        zywe[ident] = (qb, None)
    return ident + '.' + klucz


def rozpoznaj(naglowek):
    """(id, klucz, wpis) dla prawidlowego ciasteczka."""
    m = re.search(r'(?:^|;\s*)' + CIASTKO + r'=([0-9a-f]{16})\.([\w-]{43})(?:;|$)', naglowek or '')
    if m:
        w = wczytaj().get(m[1])
        if w and hmac.compare_digest(w['skrot'], skrot(m[2])):
            return m[1], m[2], w
    return None, None, None


def sesja(naglowek, ip, QBit):
    with blok:
        ident, klucz, w = rozpoznaj(naglowek)
        if not ident:
            return None
        if time.time() - w['ostatnio'] > 3600 or w['ip'] != ip:
            d = wczytaj()
            d[ident].update(ostatnio=time.time(), ip=ip)
            zapisz(d)
        qb, do = zywe.get(ident, (None, 0))
        if qb and (do is None or do > time.time()):
            return qb
        try:
            login, haslo = json.loads(szyfr(klucz).decrypt(w['dane'].encode()))
        except (InvalidToken, ValueError):
            usun(ident)
            return None
        qb = QBit.__new__(QBit)
        qb.dane = {'username': login, 'password': haslo}
        try:
            qb.zaloguj()
            zywe[ident] = (qb, None)
        except Exception as e:
            if str(e).startswith('Zły login'):  # haslo zmienione: zapamietane logowanie traci waznosc
                usun(ident)
                return None
            zywe[ident] = (qb, time.time() + 60)  # qBittorrent nie dziala, reszta panelu ma dzialac
        return qb


def odswiez(naglowek):
    """Przedluza ciasteczko przy kazdym otwarciu panelu."""
    ident, klucz, _ = rozpoznaj(naglowek)
    return {'Set_Cookie': ciastko(ident + '.' + klucz)} if ident else {}


def usun(ident):
    with blok:
        d = wczytaj()
        jest = d.pop(ident, None)
        zywe.pop(ident, None)
        zapisz(d)
        return jest


def lista(naglowek):
    to = rozpoznaj(naglowek)[0]
    return {'urzadzenia': [{'id': k, 'nazwa': w['nazwa'], 'ip': w['ip'], 'dodane': w['dodane'], 'ostatnio': w['ostatnio'], 'to': k == to}
                           for k, w in sorted(wczytaj().items(), key=lambda x: -x[1]['ostatnio'])], 'dni': DNI}


def usun_z_listy(d, naglowek):
    to = rozpoznaj(naglowek)[0]
    if d.get('inne') is True:
        with blok:
            for k in list(wczytaj()):
                if k != to:
                    usun(k)
        return 'Wylogowano wszystkie inne urządzenia.'
    return 'Urządzenie musi się teraz zalogować hasłem.' if usun(str(d.get('id', ''))) else 'Tego urządzenia nie ma już na liście.'
