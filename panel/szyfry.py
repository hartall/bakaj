"""Zaszyfrowane dyski: czym sa zaszyfrowane oraz otwieranie BitLockera (tylko do odczytu).

BitLocker i LUKS widac od razu w lsblk. FileVault, VeraCrypt i PGP rozpoznaje /usr/local/sbin/panel-szyfr (root), bo trzeba przeczytac
poczatek dysku. Instaluje go szyfr-instaluj.sh. Klucz nie jest zapisywany ani pokazywany w dzienniku.
"""
import json, os, re, subprocess, threading, time
from bakaj.core.bledy import Blad

TU = os.path.dirname(os.path.abspath(__file__))
POMOCNIK = '/usr/local/sbin/panel-szyfr'
CORESTORAGE = '53746f72-6167-11aa-aa11-00306543ecac'
NASZ = 'bakaj-'  # jak w szyfr-root.py
WAZNE = 60
blok = threading.Lock()
pamiec = {'klucz': None, 'kiedy': 0, 'szyfry': {}}


def bajty(p):
    try:
        with open(p, 'rb') as f:
            return f.read(200000)
    except OSError:
        return None


def stan():
    gotowe = os.path.exists(POMOCNIK)
    return {'gotowe': gotowe, 'stary': gotowe and bajty(POMOCNIK) != bajty(os.path.join(TU, 'szyfr-root.py')), 'polecenie': 'sudo sh ' + os.path.join(TU, 'szyfr-instaluj.sh')}


def root(d):
    if not os.path.exists(POMOCNIK):
        raise Blad('Najpierw włącz obsługę zaszyfrowanych dysków poleceniem pokazanym w Disk Managerze.')
    try:
        r = subprocess.run(['sudo', '-n', POMOCNIK], input=json.dumps(d) + '\n', capture_output=True, text=True, encoding='utf-8', timeout=300)
        w = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        w = None
    if not isinstance(w, dict) or not ('ok' in w or 'blad' in w):
        raise Blad('Pomocnik zaszyfrowanych dysków nie odpowiada. Uruchom polecenie włączające jeszcze raz.')
    if 'blad' in w:
        raise Blad(w['blad'])
    return w


def otwarty(x):
    """Odszyfrowany widok partycji, otwarty przez panel."""
    return next((y for y in x.get('children') or [] if y['type'] == 'crypt' and y['name'].startswith(NASZ)), None)


def znany(x):
    fs = x.get('fstype') or ''
    if fs == 'BitLocker':
        return ['bitlocker', True]
    if fs == 'crypto_LUKS':
        return ['luks', True]
    return ['filevault', False] if (x.get('parttype') or '').lower() == CORESTORAGE else None


def do_sprawdzenia(x):
    """Partycja albo caly dysk, o ktorym lsblk nic nie wie. Dysk z partycjami sprawdza sie po partycjach."""
    fs = x.get('fstype')
    return (fs == 'apfs' or not fs) and not znany(x) and not x.get('children') and not any(x.get('mountpoints') or []) and not (x['type'] == 'disk' and x.get('pttype'))


def rozpoznaj(l):
    """{sciezka: [rodzaj, czy na pewno]} dla dyskow z lsblk. Pyta pomocnika tylko wtedy, gdy jest o co."""
    wezly = [(d, x) for d in l if d['type'] == 'disk' for x in [d, *(c for c in d.get('children') or [] if c['type'] == 'part')]]
    w = {x['path']: znany(x) for _, x in wezly if znany(x)}
    pytac = [(x['path'], d.get('serial'), x['size'], x.get('start'), x.get('fstype')) for d, x in wezly if x['size'] and do_sprawdzenia(x)]
    zostalo = any(x['type'] == 'crypt' and x['name'].startswith(NASZ) for x in l)  # po dysku wyjetym bez zablokowania
    if not (pytac or zostalo) or not os.path.exists(POMOCNIK):
        return w
    with blok:
        if pamiec['klucz'] != (pytac, zostalo) or time.monotonic() - pamiec['kiedy'] > WAZNE:
            try:
                s = root({'akcja': 'rozpoznaj'}).get('szyfry') or {}
            except Blad:
                s = {}  # lista dyskow ma dzialac takze bez pomocnika
            pamiec.update(klucz=(pytac, zostalo), kiedy=time.monotonic(), szyfry=s)
        return {**{p: s for p, s in pamiec['szyfry'].items() if any(p == q[0] for q in pytac)}, **w}


def czysty_klucz(k):
    """Klucz odzyskiwania: 8 grup po 6 cyfr, kazda podzielna przez 11, dzieki czemu od razu widac literowke. Wszystko inne to haslo."""
    k = k if isinstance(k, str) else ''
    cyfry = re.sub(r'[\s\-–—]', '', k)
    if not cyfry or len(k) > 256:
        raise Blad('Wpisz klucz odzyskiwania albo hasło BitLocker.')
    if not re.fullmatch(r'[0-9]{40,60}', cyfry):
        return k.strip('\r\n')
    if len(cyfry) != 48:
        raise Blad('Klucz odzyskiwania ma 48 cyfr, a wpisano %d.' % len(cyfry))
    grupy = [cyfry[i:i + 6] for i in range(0, 48, 6)]
    zle = [str(i) for i, g in enumerate(grupy, 1) if int(g) % 11 or int(g) >= 720896]
    if zle:
        raise Blad('W kluczu jest literówka. Sprawdź grupę cyfr numer: %s.' % ', '.join(zle))
    return '-'.join(grupy)
