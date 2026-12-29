"""Instalowanie aktualizacji systemu i kontenerow. Robi to /usr/local/sbin/panel-akt (root), instalowany przez akt-instaluj.sh.
Tu jest tylko zlecanie po podaniu hasla i odczyt postepu."""
import json, os, subprocess, time
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
POMOCNIK = '/usr/local/sbin/panel-akt'
LIB = '/usr/local/lib/panel-akt'
DANE = '/var/lib/panel-akt'
JEDNOSTKA = 'panel-akt-praca'
CZYNNOSCI = ('system', 'jellyfin', 'qbittorrent', 'cofnij-jellyfin', 'cofnij-qbittorrent', 'dokoncz')


def wczytaj(n):
    d = jsony.wczytaj(os.path.join(DANE, n), {})
    return d if isinstance(d, dict) else {}


def bajty(p):
    try:
        with open(p, 'rb') as f:
            return f.read(200000)
    except OSError:
        return None


def aktywna():
    return subprocess.run(['systemctl', 'is-active', JEDNOSTKA], capture_output=True, text=True, timeout=10).stdout.strip() in ('active', 'activating')


def trwa():
    return wczytaj('wynik.json').get('stan') == 'trwa'


def stan():
    w = {'gotowe': os.path.exists(POMOCNIK), 'polecenie': 'sudo sh ' + os.path.join(TU, 'akt-instaluj.sh'), 'wynik': {}, 'cofnij': {}, 'powod': ''}
    if not w['gotowe']:
        return w
    if bajty(LIB + '/compose.yaml') != bajty(os.path.join(os.path.dirname(TU), 'compose.yaml')):
        w['powod'] = 'compose'
    elif bajty(POMOCNIK) != bajty(os.path.join(TU, 'akt-root.py')):
        w['powod'] = 'pomocnik'
    x = wczytaj('wynik.json')
    if x.get('stan') == 'trwa' and time.time() - x.get('kiedy', 0) > 20 and not aktywna():
        x = dict(wczytaj('wynik.json'))
        if x.get('stan') == 'trwa':
            x.update(stan='przerwane', tekst='Aktualizacja została przerwana.')
    w['wynik'] = {k: x.get(k) for k in ('stan', 'tekst', 'kiedy', 'co')} if x else {}
    for u in ('jellyfin', 'qbittorrent'):
        o = wczytaj(u + '/opis.json')
        if o.get('obraz') and not o.get('uzyta'):
            w['cofnij'][u] = {'wersja': o.get('wersja') or '', 'kiedy': o.get('kiedy')}
    return w


def zlec(d, haslo, zajety, zachowaj):
    co = d.get('co')
    if co not in CZYNNOSCI:
        raise Blad('Nieznana czynność.')
    if not os.path.exists(POMOCNIK):
        raise Blad('Najpierw włącz instalowanie aktualizacji poleceniem pokazanym w panelu.')
    haslo()
    powod = zajety()
    if powod:
        raise Blad('Nie możesz teraz zainstalować aktualizacji. %s Hasło jest poprawne.' % powod)
    if co != 'dokoncz':
        zachowaj()
    try:
        r = subprocess.run(['sudo', '-n', POMOCNIK], input=json.dumps({'akcja': co}), capture_output=True, text=True, timeout=60)
        w = json.loads(r.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        raise Blad('Pomocnik aktualizacji nie odpowiada. Uruchom polecenie włączające jeszcze raz.')
    if 'blad' in w:
        raise Blad(w['blad'])
    return w['ok']


GET = {'/api/instalacja': stan}
POST = {}  # zlecanie wymaga hasla, wiec obsluguje je panel.py
