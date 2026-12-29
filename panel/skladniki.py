"""Skladniki serwera: wersje i sprawdzanie aktualizacji. Tylko odczyt, bez praw administratora, nic nie instaluje.
Listy pakietow apt trafiaja do osobnego folderu, ktory po sprawdzeniu znika."""
import json, os, platform, re, shutil, sqlite3, ssl, subprocess, sys, tempfile, threading, time, urllib.request
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'skladniki.json')
JELLYFIN = 'http://127.0.0.1:8096/System/Info/Public'
WYDANIA = {'jellyfin': 'https://api.github.com/repos/jellyfin/jellyfin/releases/latest',
           'qbittorrent': 'https://api.github.com/repos/linuxserver/docker-qbittorrent/releases/latest'}
# id, nazwa, do czego, pakiet z wersja, wzor pakietow wchodzacych w sklad
PAKIETY = (('python', 'Python', 'Na nim działa cały panel', 'python3', r'(lib)?python3([.-].*)?'),
           ('sqlite', 'SQLite', 'Bazy: wykresy, historia, pomiary', 'libsqlite3-0', r'libsqlite3-0|sqlite3'),
           ('openssl', 'OpenSSL', 'Szyfrowanie HTTPS', 'openssl', r'openssl|libssl3.*'),
           ('samba', 'Samba', 'Udziały sieciowe SMB', 'samba', r'samba.*|smbclient|libsmbclient.*|libwbclient.*|winbind'),
           ('nm', 'NetworkManager', 'Karty sieciowe i adresy IP', 'network-manager', r'network-manager.*|libnm0'),
           ('ffmpeg', 'FFmpeg', 'Odczyt jakości filmów', 'ffmpeg', r'ffmpeg|libav.*|libsw(scale|resample).*'),
           ('mpv', 'mpv', 'Odtwarza filmy na telewizorze', 'mpv', r'mpv|libmpv.*'),
           ('chromium', 'Chromium', 'Pokazuje BAKAJ-a na telewizorze', 'chromium', r'chromium.*'),
           ('labwc', 'labwc', 'Ekran telewizora', 'labwc', r'labwc|libwlroots.*|wlr-randr'),
           ('pipewire', 'PipeWire', 'Dźwięk', 'pipewire', r'(lib)?pipewire.*|wireplumber|libspa-.*'),
           ('cec', 'HDMI-CEC', 'Pilot telewizora', 'v4l-utils', r'v4l-utils|libv4l.*'),
           ('connect', 'Raspberry Pi Connect', 'Zdalny dostęp do Raspberry Pi', 'rpi-connect', r'rpi-connect.*'),
           ('smart', 'smartmontools', 'Stan dysków w Disk Managerze', 'smartmontools', r'smartmontools'),
           ('docker', 'Docker', 'Uruchamia Jellyfin i qBittorrenta', 'docker-ce', r'docker-.*|containerd\.io'),
           ('compose', 'Docker Compose', 'Ustawienia kontenerów', 'docker-compose-plugin', r'docker-compose-plugin'))
JADRO = r'linux-(image|headers|kbuild).*|raspi-firmware|rpi-eeprom|firmware-.*'
AKTUALIZACJA = re.compile(r'^([a-z0-9][a-z0-9+.-]*)/(\S+) (\S+) \S+ \[upgradable from: ([^\]\s]+)\]$', re.M)
blok = threading.Lock()


def polecenie(*a, timeout=60):
    return subprocess.run(a, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, LC_ALL='C'))


def krotka(w):
    """2:4.22.11+dfsg-0+deb13u3 -> 4.22.11"""
    m = re.match(r'(?:\d+:)?(\d+(?:\.\d+)*)', w or '')
    return m[1] if m else (w or '')


def liczby(w):
    l = [int(x) for x in re.findall(r'\d+', krotka((w or '').lstrip('v')))]
    while l and l[-1] == 0:
        l.pop()
    return l


def zainstalowane():
    r = polecenie('dpkg-query', '-W', '-f', '${Package} ${db:Status-Status} ${Version}\\n', *[p[3] for p in PAKIETY], 'linux-image-rpi-2712')
    return {x[0]: x[2] for x in (l.split() for l in r.stdout.splitlines()) if len(x) == 3 and x[1] == 'installed'}


def system():
    try:
        with open('/etc/os-release', encoding='utf-8') as f:
            d = dict(l.rstrip('\n').split('=', 1) for l in f if '=' in l)
        with open('/etc/debian_version') as f:
            pelna = f.read().strip()
    except (OSError, ValueError):
        return 'Linux'
    return '%s (%s)' % (pelna if re.fullmatch(r'\d+(\.\d+)*', pelna) else d.get('VERSION_ID', '').strip('"'), d.get('VERSION_CODENAME', ''))


def pobierz(url, timeout):
    siec = urllib.request.build_opener(urllib.request.ProxyHandler({})) if url.startswith('http://127.') else urllib.request.build_opener()
    with siec.open(urllib.request.Request(url, headers={'User-Agent': 'media-panel', 'Accept': 'application/json'}), timeout=timeout) as r:
        return json.loads(r.read(3_000_000))


def wersja_jellyfin():
    try:
        return str(pobierz(JELLYFIN, 4)['Version'])[:30]
    except (OSError, ValueError, KeyError, TypeError):
        return ''


def wersja_qb(qb):
    try:
        return qb('app/version').strip().lstrip('v')[:30]
    except Exception:
        return ''


def stan(qb):
    w, m = jsony.wczytaj(PLIK, {}), zainstalowane()
    akt = [a for a in w.get('pakiety', []) if isinstance(a, dict)]
    kiedy = w.get('kiedy')

    def pakiety(wzor):
        return [a for a in akt if re.fullmatch(wzor, a['nazwa'])]
    apt_ok = kiedy and not w.get('blad_apt')
    jadro = m.get('linux-image-rpi-2712', '')
    restart = os.path.exists('/run/reboot-required') or bool(jadro and liczby(jadro) != liczby(platform.release()))
    lista = [{'id': 'system', 'nazwa': 'Debian (Raspberry Pi OS)', 'opis': 'System operacyjny', 'wersja': system(), 'nowa': '', 'ile': len(akt), 'znane': bool(apt_ok)},
             {'id': 'jadro', 'nazwa': 'Jądro i firmware', 'opis': 'Obsługa samego Raspberry Pi', 'wersja': platform.release().split('+')[0],
              'nowa': next((krotka(a['nowa']) for a in akt if a['nazwa'] == 'linux-image-rpi-2712'), ''), 'ile': len(pakiety(JADRO)), 'znane': bool(apt_ok), 'restart': restart}]
    for i, nazwa, opis, pakiet, wzor in PAKIETY:
        if pakiet not in m and i in ('mpv', 'chromium', 'labwc', 'pipewire', 'cec', 'connect', 'smart'):
            continue
        l = pakiety(wzor)
        lista.append({'id': i, 'nazwa': nazwa, 'opis': opis, 'wersja': krotka(m.get(pakiet, '')), 'ile': len(l), 'znane': bool(apt_ok),
                      'nowa': next((krotka(a['nowa']) for a in l if a['nazwa'] == pakiet), '')})
    for i, nazwa, opis, wersja in (('jellyfin', 'Jellyfin', 'Kontener, serwer filmów', wersja_jellyfin()), ('qbittorrent', 'qBittorrent', 'Kontener, pobieranie i logowanie do panelu', wersja_qb(qb))):
        x = w.get(i) or {}
        nowsza = bool(wersja and x.get('wersja') and liczby(x['wersja']) > liczby(wersja))
        lista.append({'id': i, 'nazwa': nazwa, 'opis': opis, 'wersja': wersja, 'nowa': x['wersja'] if nowsza else '', 'ile': int(nowsza), 'znane': bool(wersja and x.get('wersja')),
                      'duza': nowsza and liczby(x['wersja'])[:1] != liczby(wersja)[:1]})
    return {'lista': lista, 'kiedy': kiedy, 'bledy': w.get('bledy', []), 'pakiety': akt, 'bezp': sum('security' in a['zrodlo'] for a in akt)}


def sprawdz_apt():
    baza = os.path.expanduser('~/.cache/media-panel')
    os.makedirs(baza, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=baza, prefix='apt-') as t:
        os.makedirs(os.path.join(t, 'l', 'partial'))
        os.makedirs(os.path.join(t, 'c'))
        o = ['-o', 'Dir::State::Lists=%s/l' % t, '-o', 'Dir::Cache=%s/c' % t, '-o', 'Debug::NoLocking=1', '-o', 'Acquire::Languages=none',
             '-o', 'APT::Sandbox::User=', '-o', 'APT::Update::Error-Mode=any', '-o', 'Acquire::http::Timeout=20', '-o', 'Acquire::https::Timeout=20']
        r = polecenie('apt-get', 'update', *o, timeout=150)
        if r.returncode:
            print('skladniki: %s' % r.stderr.strip()[-400:], file=sys.stderr, flush=True)
            raise Blad('Nie udało się pobrać listy pakietów systemu.')
        r = polecenie('apt', 'list', '--upgradable', *o, timeout=60)
        if r.returncode:
            raise Blad('Nie udało się odczytać listy pakietów systemu.')
        return [{'nazwa': n, 'zrodlo': z[:80], 'nowa': nowa[:60], 'stara': stara[:60]} for n, z, nowa, stara in AKTUALIZACJA.findall(r.stdout)][:1000]


def sprawdz(d=None):
    if not blok.acquire(blocking=False):
        raise Blad('Sprawdzanie już trwa.')
    try:
        stare = jsony.wczytaj(PLIK, {})
        if shutil.disk_usage(os.path.expanduser('~')).free < 1e9:
            raise Blad('Na karcie systemowej jest mniej niż 1 GB wolnego miejsca.')
        w, bledy = {'kiedy': int(time.time())}, []
        try:
            w['pakiety'] = sprawdz_apt()
        except (Blad, OSError, subprocess.TimeoutExpired) as e:
            w.update(pakiety=stare.get('pakiety', []), blad_apt=True)
            bledy.append(str(e) if isinstance(e, Blad) else 'Sprawdzanie pakietów systemu trwało zbyt długo.')
        for n, nazwa in (('jellyfin', 'Jellyfin'), ('qbittorrent', 'qBittorrent')):
            try:
                x = pobierz(WYDANIA[n], 15)
                wersja = krotka(str(x['tag_name']).lstrip('v'))
                if not re.fullmatch(r'\d+(\.\d+)+', wersja):
                    raise ValueError(wersja)
                w[n] = {'wersja': wersja, 'data': str(x.get('published_at') or '')[:10]}
            except (OSError, ValueError, KeyError, TypeError) as e:
                print('skladniki %s: %r' % (n, e), file=sys.stderr, flush=True)
                bledy.append('Nie udało się sprawdzić najnowszej wersji %s.' % nazwa)
        w['bledy'] = bledy
        jsony.zapisz(PLIK, w)
    finally:
        blok.release()
    if bledy:
        return 'Sprawdzono częściowo. ' + ' '.join(bledy)
    return 'Sprawdzono aktualizacje.'
