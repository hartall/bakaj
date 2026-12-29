"""Programy uruchamiane przez Dockera: lista do Ustawien i przyciski w menu. Tylko odczyt, bez praw administratora.
Lista pochodzi z compose.yaml, a dzialanie poznajemy po odpowiedzi na porcie."""
import http.client, json, os, re, ssl, subprocess, threading
from concurrent.futures import ThreadPoolExecutor
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony

COMPOSE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'compose.yaml')
PLIK = os.path.join(DANE, 'docker.json')
CGROUP = '/sys/fs/cgroup/system.slice'
NAZWY = {'jellyfin': 'Jellyfin', 'qbittorrent': 'qBittorrent'}
ID = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,62}')
blok = threading.Lock()
pamiec = {}  # klucz pliku compose -> uslugi


def uslugi():
    try:
        s = os.stat(COMPOSE)
    except OSError:
        raise Blad('Nie ma pliku compose.yaml z listą programów.')
    klucz = (s.st_mtime_ns, s.st_size)
    if klucz not in pamiec:
        try:
            r = subprocess.run(['docker', 'compose', '-f', COMPOSE, 'config', '--format', 'json'], capture_output=True, text=True, timeout=20)
            d = json.loads(r.stdout)['services'] if not r.returncode else None
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            d = None
        if not isinstance(d, dict):
            raise Blad('Nie udało się odczytać pliku compose.yaml.')
        w = []
        for n, x in d.items():
            if not ID.fullmatch(n):
                continue
            porty = [{'port': int(p['published']), 'typ': p.get('protocol') or 'tcp', 'lokalny': str(p.get('host_ip') or '').startswith('127.')}
                     for p in x.get('ports') or [] if str(p.get('published') or '').isdigit()]
            w.append({'id': n, 'nazwa': NAZWY.get(n.lower(), n[:1].upper() + n[1:]), 'obraz': str(x.get('image') or '')[:200], 'porty': porty})
        pamiec.clear()
        pamiec[klucz] = w
    return pamiec[klucz]


def odpowiedz(port, szyfr=False):
    """Kod HTTP albo None."""
    c = http.client.HTTPSConnection('127.0.0.1', port, timeout=2, context=ssl._create_unverified_context()) if szyfr else http.client.HTTPConnection('127.0.0.1', port, timeout=2)
    try:
        c.request('GET', '/', headers={'User-Agent': 'media-panel'})
        return c.getresponse().status
    except (OSError, http.client.HTTPException):
        return None
    finally:
        c.close()


def zbadaj(u):
    """Dokleja adres strony i to, czy program odpowiada. Bez portow stan jest nieznany."""
    tcp = [p for p in u['porty'] if p['typ'] == 'tcp']
    for p in tcp:
        kod = odpowiedz(p['port'])
        if kod is None:
            continue
        https = kod == 400 and odpowiedz(p['port'], True) is not None
        return dict(u, dziala=True, adres=None if p['lokalny'] else {'port': p['port'], 'https': https})
    p = next((p for p in tcp if not p['lokalny']), None)
    return dict(u, dziala=False if tcp else None, adres={'port': p['port'], 'https': False} if p else None)


def uruchomione():
    try:
        return sum(bool(re.fullmatch(r'docker-[0-9a-f]{64}\.scope', n)) for n in os.listdir(CGROUP))
    except OSError:
        return 0


def ustawienia():
    d = jsony.wczytaj(PLIK, {})
    d = d if isinstance(d, dict) else {}
    u = d.get('ukryte')
    return {'menu': d.get('menu') is True, 'ukryte': [x for x in u if isinstance(x, str)] if isinstance(u, list) else []}


def stan():
    w = dict(ustawienia(), lista=[], inne=0, blad='')
    try:
        l = uslugi()
    except Blad as e:
        return dict(w, blad=str(e))
    if l:
        with ThreadPoolExecutor(min(8, len(l))) as p:
            w['lista'] = list(p.map(zbadaj, l))
    w['inne'] = max(0, uruchomione() - len(l))
    return w


def ustaw(d):
    menu, ukryte = d.get('menu'), d.get('ukryte')
    if type(menu) is not bool or not isinstance(ukryte, list) or len(ukryte) > 100 or not all(isinstance(x, str) and ID.fullmatch(x) for x in ukryte):
        raise Blad('Nieprawidłowe ustawienia.')
    with blok:
        jsony.zapisz(PLIK, {'menu': menu, 'ukryte': sorted(set(ukryte))})
    return 'Zapisano.'


GET = {'/api/docker': stan}
POST = {'/api/docker': ustaw}
