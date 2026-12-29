#!/usr/bin/env python3
"""Instalator BAKAJ dla Raspberry Pi OS (64-bit, Debian 13). Uruchamia go instaluj.sh.

Najpierw wszystkie pytania, potem praca bez pytan. Gdy krok sie nie uda, mozna go powtorzyc; kazdy krok mozna bezpiecznie wykonac drugi raz.
Hasla sa tylko w pamieci: nie trafiaja do dziennika ani do listy procesow.
"""
import contextlib, datetime, json, os, pwd, re, shutil, socket, ssl, subprocess, sys, tarfile, threading, time, traceback, urllib.request

TU = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, TU)
import dysk, okna, uslugi
from okna import Blad, Koniec, info, pisz, pytanie, sh, udaje_sie, wpisz, wybor

ZRODLO = os.path.dirname(TU)
DOM = os.path.expanduser('~')
JA = pwd.getpwuid(os.getuid()).pw_name if os.name == 'posix' else 'test'
BAZA = os.path.join(DOM, 'media-server')
PANEL = os.path.join(BAZA, 'qbittorrent')
TAJNE = os.path.join(DOM, '.config', 'media-panel')
JEDNOSTKI = os.path.join(DOM, '.config', 'systemd', 'user')
BIN = os.path.join(DOM, '.local', 'bin')
ZNACZNIK = os.path.join(BAZA, '.instalator.json')  # {'gotowe': bool, 'telewizor': bool}
PAKIETY = ('ca-certificates curl openssl cron python3 python3-cryptography python3-pil ffmpeg network-manager iputils-ping '
           'samba samba-common-bin samba-vfs-modules smbclient smartmontools fdisk dosfstools cryptsetup-bin ntfs-3g exfatprogs').split()
PAKIETY_TV = 'mpv chromium v4l-utils wlr-randr'.split()
DOCKER = 'docker-ce docker-ce-cli containerd.io docker-compose-plugin'.split()
GRUPY = ('adm', 'netdev', 'docker')  # dziennik systemu, karty sieciowe, stan kontenerow
GRUPY_TV = ('video', 'input', 'render', 'audio')
POMOCNICY = (('udzialy-instaluj.sh', 'SMB Manager'), ('siec-instaluj.sh', 'Activity Log i wykrywanie DHCP'),
             ('woluminy-instaluj.sh', 'Disk Manager'), ('szyfr-instaluj.sh', 'zaszyfrowane dyski'), ('akt-instaluj.sh', 'aktualizacje z panelu'))
PORTY = {8080: 'qBittorrent', 8090: 'BAKAJ', 8096: 'Jellyfin'}

COMPOSE = '''services:
  jellyfin:
    image: jellyfin/jellyfin:latest
    user: "1000:1000"
    ports:
      - "8096:8096"
    volumes:
      - ./jellyfin/config:/config
      - ./jellyfin/cache:/cache
      - /mnt/media:/media:ro
    restart: unless-stopped

  qbittorrent:
    image: lscr.io/linuxserver/qbittorrent:latest
    environment:
      - PUID=1000
      - PGID=1000
      - TZ=%s
      - WEBUI_PORT=8080
    ports:
      - "8080:8080"
      - "6881:6881"
      - "6881:6881/udp"
    volumes:
      - ./qbittorrent:/config
      - /mnt/media/pobrane:/downloads
      - ./torrenty:/torrenty
    restart: unless-stopped
'''
SAMBA = '''# Ustawienia BAKAJ. Udzialami i kontami zarzadza SMB Manager w panelu.
[global]
   workgroup = WORKGROUP
   server role = standalone server
   map to guest = never
   hosts allow = 127. 10. 172.16.0.0/12 192.168.
   load printers = no
   disable spoolss = yes

[torrenty]
   comment = Tu wrzucaj pliki .torrent
   path = %(baza)s/torrenty
   valid users = %(ja)s
   read only = no
   create mask = 0644
   directory mask = 0755

[dysk]
   comment = Caly dysk z filmami
   path = /mnt/media
   valid users = %(ja)s
   read only = no
   create mask = 0644
   directory mask = 0755
   vfs objects = recycle
   recycle:repository = .kosz
   recycle:keeptree = yes
   recycle:versions = yes
   recycle:touch = yes
   recycle:directory_mode = 0755
'''


# ---------- pomocnicze ----------
def czytaj(p, brak=''):
    try:
        with open(p, encoding='utf-8') as f:
            return f.read()
    except OSError:
        return brak


def pisz_plik(p, t, prawa=0o644):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    os.chmod(p + '.tmp', prawa)
    os.replace(p + '.tmp', p)


def pisz_root(p, t):
    sh('tee', p, root=True, wejscie=t, tajne=True)
    sh('chmod', '644', p, root=True)


def znacznik():
    try:
        return json.loads(czytaj(ZNACZNIK) or 'null')
    except ValueError:
        return None


def compose(*a, **k):
    return sh('docker', 'compose', '-p', 'media-server', '--project-directory', BAZA, '-f', BAZA + '/compose.yaml', *a, root=True, **k)


def uzytkownika(*a, **k):
    os.environ.setdefault('XDG_RUNTIME_DIR', '/run/user/%d' % os.getuid())
    okna.SRODOWISKO.setdefault('XDG_RUNTIME_DIR', os.environ['XDG_RUNTIME_DIR'])
    return sh('systemctl', '--user', *a, **k)


def adres():
    m = re.search(r'\bsrc (\S+)', sh('ip', '-4', 'route', 'get', '1.1.1.1', wolno=True))
    return m[1] if m else '127.0.0.1'


def wersja(folder):
    m = re.search(r"const panelReleases=\[\s*\['([\d.]+)'", czytaj(os.path.join(folder, 'panel.html')))
    return m[1] if m else '?'


def aktualizator():
    """Lista plikow programu jest tylko w panel/aktualizuj.py."""
    p = os.path.join(ZRODLO, 'panel')
    if p not in sys.path:
        sys.path.append(p)
    import aktualizuj
    return aktualizuj


# ---------- sprawdzenia ----------
def sprawdz_system():
    if not hasattr(os, 'getuid') or os.getuid() == 0:
        raise Blad('Uruchom instalator bez sudo, jako zwykły użytkownik.')
    wydanie = dict(l.split('=', 1) for l in czytaj('/etc/os-release').splitlines() if '=' in l)
    if wydanie.get('VERSION_CODENAME', '').strip('"') != 'trixie':
        raise Blad('Potrzebny jest Raspberry Pi OS oparty na Debianie 13 (trixie). Ten system to: %s.' % wydanie.get('PRETTY_NAME', 'nieznany').strip('"'))
    if sh('dpkg', '--print-architecture').strip() != 'arm64':
        raise Blad('Potrzebna jest wersja 64-bitowa systemu (Raspberry Pi OS 64-bit).')
    if os.getuid() != 1000 or os.getgid() != 1000 or DOM != '/home/' + JA:
        raise Blad('Uruchom instalator z konta utworzonego przy nagrywaniu systemu (pierwszego użytkownika). Obecne konto: %s.' % JA)
    if not re.fullmatch(r'[a-z_][a-z0-9_-]{0,30}', JA):
        raise Blad('Nazwa użytkownika „%s” zawiera nietypowe znaki.' % JA)
    if shutil.disk_usage('/').free < 8 * 10 ** 9:
        raise Blad('Na karcie systemowej jest za mało miejsca. Potrzeba co najmniej 8 GB.')


def sprawdz_internet():
    try:
        urllib.request.urlopen('https://download.docker.com/linux/debian/gpg', timeout=15).close()
    except (OSError, ValueError):
        raise Blad('Brak internetu. Połącz Raspberry Pi z siecią i uruchom instalator jeszcze raz.')


def sprawdz_porty():
    zajete = []
    for p, n in PORTY.items():
        with socket.socket() as s:
            s.settimeout(1)
            if s.connect_ex(('127.0.0.1', p)) == 0:
                zajete.append('%d (%s)' % (p, n))
    if zajete:
        raise Blad('Te porty są już zajęte przez inne programy: %s. Zatrzymaj je i uruchom instalator jeszcze raz.' % ', '.join(zajete))


def uprawnienia():
    """Haslo administratora raz na poczatku, a potem odnawianie w tle."""
    pisz('Instalator potrzebuje uprawnień administratora (sudo).')
    if subprocess.run(['sudo', '-v']).returncode:
        raise Blad('Bez uprawnień administratora nie można zainstalować programu.')

    def pilnuj():
        while True:
            time.sleep(50)
            subprocess.run(['sudo', '-n', '-v'], stdin=subprocess.DEVNULL, capture_output=True)
    threading.Thread(target=pilnuj, daemon=True).start()


# ---------- pytania ----------
def anuluj_jesli(x):
    if x is None:
        raise Koniec
    return x


def zapytaj_haslo(tekst, puste=False):
    while True:
        h = anuluj_jesli(wpisz(tekst + '\n\nOd 8 do 64 znaków: litery bez polskich znaków, cyfry i znaki specjalne, bez spacji.' + (' Puste pole = konto bez hasła.' if puste else ''), tajne=True))
        if puste and not h:
            return ''
        if not re.fullmatch(r'[!-~]{8,64}', h):
            info('To hasło jest za krótkie albo ma niedozwolone znaki.', 'Popraw')
        elif anuluj_jesli(wpisz('Wpisz to samo hasło jeszcze raz.', tajne=True)) != h:
            info('Hasła są różne.', 'Popraw')
        else:
            return h


def zapytaj_login():
    while True:
        t = anuluj_jesli(wpisz('Login do BAKAJ i qBittorrenta.\n\nOd 3 do 30 znaków: litery bez polskich znaków, cyfry, - i _.', 'admin')).strip()
        if re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{2,29}', t):
            return t
        info('Taki login nie jest dozwolony.', 'Popraw')


def zapytaj_grupe(kto, domyslna, zajeta=None):
    while True:
        t = uslugi.nazwa_grupy(anuluj_jesli(wpisz('Nazwa folderu z filmami dla %s.\n\nMożesz zostawić proponowaną. Do 20 znaków, bez polskich liter.' % kto, domyslna)))
        if t and t.lower() != (zajeta or '').lower():
            return t
        info('Ta nazwa jest zajęta albo ma niedozwolone znaki.', 'Popraw')


def pytania(telewizor):
    o = {'telewizor': telewizor, 'dysk': dysk.wybierz(ZRODLO)}
    kto = anuluj_jesli(wybor('Kto będzie korzystać z BAKAJ?', [('dorosli', 'Tylko dorośli'), ('dzieci', 'Dorośli i dzieci')]))
    o['dzieci'] = kto == 'dzieci'
    if o['dzieci']:
        a = zapytaj_grupe('dorosłych', uslugi.DOROSLI)
        o['foldery'] = uslugi.plan(True, a, zapytaj_grupe('dzieci', uslugi.DZIECI, a))
    else:
        o['foldery'] = uslugi.plan(False)
    o['login'] = zapytaj_login()
    o['konto'] = uslugi.RODZIC if o['dzieci'] else o['login']
    o['haslo'] = zapytaj_haslo('Hasło do BAKAJ.\n\nTo samo hasło dostaną: qBittorrent, Jellyfin (konto %s) i foldery sieciowe. Później możesz je zmienić osobno.' % o['konto'])
    o['haslo_dziecka'] = zapytaj_haslo('Hasło konta %s w Jellyfinie.' % uslugi.DZIECKO, True) if o['dzieci'] else ''
    return o


def podsumowanie(o):
    return pytanie('\n'.join([
        'Sprawdź wybór. Po kliknięciu „Instaluj” instalator pracuje sam przez kilkanaście minut.', '',
        'Dysk:    ' + o['dysk']['opis'],
        'Foldery: ' + ', '.join(x['cel'] for x in o['foldery']),
        'Konta:   %s (pełny dostęp)%s' % (o['konto'], ', %s (tylko filmy dla dzieci)' % uslugi.DZIECKO if o['dzieci'] else ''),
        'Telewizor: ' + ('BAKAJ na pełnym ekranie po włączeniu' if o['telewizor'] else 'bez telewizora'), '',
        'Zostaną zainstalowane:',
        '- z repozytorium systemu: Samba, FFmpeg, narzędzia dysków' + (', mpv, Chromium' if o['telewizor'] else ''),
        '- z download.docker.com: Docker',
        '- z Docker Hub i lscr.io: Jellyfin i qBittorrent']), 'Instaluj', 'Przerwij')


# ---------- kroki ----------
def apt(*a, **k):
    # Status-Fd=1: apt podaje procenty na zwyklym wyjsciu, bo sudo zamyka inne kanaly
    sh('apt-get', '-o', 'DPkg::Lock::Timeout=600', '-o', 'APT::Status-Fd=1', *a, root=True, timeout=3600, postep=okna.postep_apt, **k)


def k_pakiety(o):
    apt('update', opis='Pobieram listę programów', zakres=(0, .05))
    apt('install', '-y', '--no-install-recommends', *PAKIETY, *(PAKIETY_TV if o['telewizor'] else ()), opis='Instaluję programy', zakres=(.05, 1))


def k_dysk(o):
    dysk.przygotuj(o['dysk'])
    for f in ('pobrane', '.kosz', *(x['cel'] for x in o['foldery'])):
        os.makedirs(os.path.join(dysk.CEL, f), exist_ok=True)


def k_docker(o):
    if not udaje_sie('docker', 'compose', 'version', root=True):
        sh('install', '-m', '0755', '-d', '/etc/apt/keyrings', root=True)
        sh('curl', '-fsSL', '--retry', '3', '-o', '/etc/apt/keyrings/docker.asc', 'https://download.docker.com/linux/debian/gpg', root=True)
        sh('chmod', 'a+r', '/etc/apt/keyrings/docker.asc', root=True)
        pisz_root('/etc/apt/sources.list.d/docker.sources', 'Types: deb\nURIs: https://download.docker.com/linux/debian\nSuites: trixie\nComponents: stable\n'
                                                             'Architectures: arm64\nSigned-By: /etc/apt/keyrings/docker.asc\n')
        apt('update', opis='Pobieram listę programów Dockera', zakres=(0, .1))
        apt('install', '-y', '--no-install-recommends', *DOCKER, opis='Instaluję Dockera', zakres=(.1, .95))
    # po starcie systemu kontenery maja ruszyc dopiero po podlaczeniu dysku; bez dysku Docker i tak dziala
    sh('mkdir', '-p', '/etc/systemd/system/docker.service.d', root=True)
    pisz_root('/etc/systemd/system/docker.service.d/bakaj.conf', '[Unit]\nAfter=mnt-media.mount\n')
    sh('systemctl', 'daemon-reload', root=True)
    sh('systemctl', 'enable', '--now', 'docker', root=True)


def program():
    """Uklada pliki programu. Danych (tagi.json, bazy, konfiguracja) nie rusza."""
    a, skad = aktualizator(), os.path.join(ZRODLO, 'panel')
    pliki = a.wszystkie(skad)
    if 'panel.py' not in pliki or 'panel.html' not in pliki:
        raise Blad('Paczka instalatora jest niepełna. Pobierz ją jeszcze raz.')
    for n in pliki:
        cel = a.gdzie(PANEL, n)
        os.makedirs(os.path.dirname(cel), exist_ok=True)
        with open(a.gdzie(skad, n), 'rb') as f:
            b = f.read()
        if n in a.ADMIN:  # te pliki maja w sobie nazwe uzytkownika; aktualizacja.py zna te zamiane
            b = b.replace(b'hartall', JA.encode())
        with open(cel + '.tmp', 'wb') as f:
            f.write(b)
        os.chmod(cel + '.tmp', 0o755 if n.endswith('.sh') or n == 'panel.py' else 0o644)
        os.replace(cel + '.tmp', cel)
    for n in a.USUNIETE:
        if n not in pliki and os.path.isfile(a.gdzie(PANEL, n)):
            os.unlink(a.gdzie(PANEL, n))


def k_pliki(o):
    for f in ('jellyfin/config', 'jellyfin/cache', 'torrenty', 'qbittorrent/kolejka'):
        os.makedirs(os.path.join(BAZA, f), exist_ok=True)
    pisz_plik(ZNACZNIK, json.dumps({'gotowe': False, 'telewizor': o['telewizor']}))
    program()
    if not os.path.exists(PANEL + '/tagi.json'):
        pisz_plik(PANEL + '/tagi.json', '{}')
    if not os.path.exists(BAZA + '/compose.yaml'):
        strefa = czytaj('/etc/timezone').strip() or os.path.realpath('/etc/localtime').partition('zoneinfo/')[2]
        pisz_plik(BAZA + '/compose.yaml', COMPOSE % (strefa if re.fullmatch(r'[A-Za-z0-9_+/-]+', strefa) else 'Europe/Warsaw'))
    certyfikat()


def certyfikat():
    k = TAJNE + '/tls8090'
    if os.path.exists(k + '/panel.crt') and os.path.exists(k + '/panel.key'):
        return
    os.makedirs(k, mode=0o700, exist_ok=True)
    os.chmod(TAJNE, 0o700)
    n = socket.gethostname()
    sh('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-sha256', '-days', '3650', '-subj', '/CN=BAKAJ', '-keyout', k + '/panel.key', '-out', k + '/panel.crt',
       '-addext', 'subjectAltName=DNS:%s,DNS:%s.local,DNS:localhost,IP:127.0.0.1,IP:%s' % (n, n, adres()))
    os.chmod(k + '/panel.key', 0o600)


def k_kontenery(o):
    compose('--progress', 'plain', 'pull', timeout=5400, opis='Pobieram Jellyfina i qBittorrenta', zakres=(0, .9), postep=okna.PostepObrazow())
    compose('up', '-d', timeout=600, opis='Uruchamiam kontenery', zakres=(.9, 1))


def k_qbittorrent(o):
    okna.pasek.praca('Czekam na qBittorrenta', 0, .5)
    qb = uslugi.qbittorrent(PANEL, compose, o['login'], o['haslo'])
    okna.pasek.praca('Tworzę foldery i tagi, qBittorrent uruchomi się ponownie', .5, 1)
    uslugi.tagi(PANEL, qb, o['foldery'])


def k_jellyfin(o):
    okna.pasek.praca('Czekam na Jellyfina, pierwszy start trwa do kilku minut', 0, .7)
    uslugi.jellyfin(PANEL, o['konto'], o['haslo'], o['foldery'], o['haslo_dziecka'])


def k_samba(o):
    smb = '/etc/samba/smb.conf'
    if 'include = /etc/samba/panel.conf' not in czytaj(smb):
        if not os.path.exists(smb + '.przed-bakaj'):
            sh('cp', '-p', smb, smb + '.przed-bakaj', root=True)
        pisz_root(smb, SAMBA % {'baza': BAZA, 'ja': JA})
        if not udaje_sie('testparm', '-s', smb):
            sh('cp', '-p', smb + '.przed-bakaj', smb, root=True)
            raise Blad('Samba nie przyjęła ustawień. Przywrócono poprzednie.')
    sh('smbpasswd', '-s', '-a', JA, root=True, wejscie='%s\n%s\n' % (o['haslo'], o['haslo']))
    sh('systemctl', 'enable', 'smbd', 'nmbd', root=True)
    sh('systemctl', 'restart', 'smbd', 'nmbd', root=True)


def pomocnicy():
    for i, (plik, opis) in enumerate(POMOCNICY):
        sh('sh', os.path.join(PANEL, plik), root=True, timeout=900, opis='Włączam: ' + opis, zakres=(i * .2, i * .2 + .2))


def k_panel(o):
    for g in (*GRUPY, *(GRUPY_TV if o['telewizor'] else ())):
        udaje_sie('usermod', '-aG', g, JA, root=True)
    pomocnicy()
    pisz_plik(JEDNOSTKI + '/media-panel.service', czytaj(ZRODLO + '/kiosk/media-panel.service'))
    sh('loginctl', 'enable-linger', JA, root=True)
    uzytkownika('daemon-reload')
    uzytkownika('enable', 'media-panel')
    uzytkownika('restart', 'media-panel')
    linia = '0 4 * * * /usr/bin/python3 %s/codziennie.py >/dev/null 2>>%s/codziennie.log' % (PANEL, PANEL)
    stare = [l for l in sh('crontab', '-l', wolno=True).splitlines() if 'codziennie.py' not in l and not l.startswith('no crontab')]
    sh('crontab', '-', wejscie='\n'.join(stare + [linia]) + '\n')


def k_telewizor(o):
    for n in ('jam-kiosk', 'jam-pilot'):
        pisz_plik(BIN + '/' + n, czytaj(ZRODLO + '/kiosk/' + n), 0o755)
        pisz_plik(JEDNOSTKI + '/' + n + '.service', czytaj(ZRODLO + '/kiosk/' + n + '.service'))
    uzytkownika('daemon-reload')
    uzytkownika('enable', 'jam-kiosk', 'jam-pilot')  # ruszaja po ponownym uruchomieniu, gdy dzialaja nowe grupy
    if shutil.which('raspi-config'):
        sh('raspi-config', 'nonint', 'do_boot_behaviour', 'B4', root=True)  # pulpit bez pytania o haslo
        udaje_sie('raspi-config', 'nonint', 'do_blanking', '1', root=True)  # ekran nie gasnie
    else:
        pisz('   Włącz w systemie automatyczne logowanie do pulpitu, inaczej BAKAJ nie pokaże się na telewizorze.')


def odpowiada_panel(ile=60):
    bez = ssl.create_default_context()
    bez.check_hostname, bez.verify_mode = False, ssl.CERT_NONE  # wlasny certyfikat na tym samym urzadzeniu
    koniec = time.monotonic() + ile
    while time.monotonic() < koniec:
        with contextlib.suppress(OSError):
            with urllib.request.urlopen('https://127.0.0.1:8090/', timeout=10, context=bez) as r:
                if r.status == 200 and b'panelReleases' in r.read():
                    return
        time.sleep(2)
    raise Blad('BAKAJ nie odpowiada. Szczegóły: journalctl --user -u media-panel -n 50')


def k_sprawdz(o):
    okna.pasek.praca('Sprawdzam, czy wszystko działa')
    odpowiada_panel()
    if not dysk.podlaczony():
        raise Blad('Dysk na filmy nie jest podłączony.')
    for u in ('jellyfin', 'qbittorrent'):
        if not compose('ps', '--status', 'running', '-q', u).strip():
            raise Blad('Kontener %s nie działa.' % u)
    if not uslugi.czekaj_na_jellyfina():
        raise Blad('Jellyfin nie został skonfigurowany.')
    pisz_plik(ZNACZNIK, json.dumps({'gotowe': True, 'telewizor': o['telewizor']}))


# (opis, funkcja, czy mozna pominac, ile miejsca na pasku: mniej wiecej tyle, ile trwa)
KROKI = [('Programy systemowe', k_pakiety, False, 25), ('Dysk na filmy', k_dysk, False, 5), ('Docker', k_docker, False, 12), ('Pliki BAKAJ', k_pliki, False, 2),
         ('Jellyfin i qBittorrent', k_kontenery, False, 28), ('Ustawienia qBittorrenta, foldery i tagi', k_qbittorrent, False, 6),
         ('Ustawienia Jellyfina i konta', k_jellyfin, True, 9), ('Foldery sieciowe', k_samba, False, 2), ('Panel BAKAJ', k_panel, False, 7),
         ('Telewizor i pilot', k_telewizor, True, 2), ('Sprawdzenie', k_sprawdz, False, 2)]


def wykonaj(kroki, o):
    """Wykonuje kroki i przesuwa pasek postepu. Zwraca nazwy pominietych."""
    pominiete, razem, bylo = [], sum(k[3] for k in kroki), 0
    try:
        for i, (nazwa, f, mozna, waga) in enumerate(kroki, 1):
            od, do = 100 * bylo / razem, 100 * (bylo + waga) / razem
            bylo += waga
            while True:
                pisz('[%d/%d] %s' % (i, len(kroki), nazwa))
                okna.pasek.krok(od, do, nazwa)
                poczatek = time.monotonic()
                try:
                    f(o)
                    s = int(time.monotonic() - poczatek)
                    pisz('   Gotowe (%d:%02d)' % (s // 60, s % 60))
                    break
                except Koniec:
                    raise
                except Exception as e:  # takze bledy modulow panelu; krok mozna powtorzyc
                    okna.log('BLAD: ' + traceback.format_exc())
                    co = wybor('Krok „%s” się nie udał.\n\n%s\n\nSzczegóły: %s' % (nazwa, e, okna.LOG),
                               [('znowu', 'Spróbuj ponownie')] + ([('pomin', 'Pomiń ten krok')] if mozna else []))
                    if co is None:
                        raise Koniec
                    if co == 'pomin':
                        pominiete.append(nazwa)
                        break
    finally:
        okna.pasek.koniec()
    return pominiete


# ---------- czynnosci ----------
def instaluj(telewizor):
    if not znacznik():
        sprawdz_porty()
    o = pytania(telewizor)
    if not podsumowanie(o):
        raise Koniec
    pominiete = wykonaj([k for k in KROKI if telewizor or k[1] is not k_telewizor], o)
    ip = adres()
    t = ['BAKAJ jest zainstalowany.', '', 'Panel:        https://%s:8090' % ip, 'Jellyfin:     http://%s:8096' % ip, 'qBittorrent:  http://%s:8080' % ip,
         'Foldery:      \\\\%s (login: %s)' % (ip, JA), '', 'Login do panelu: ' + o['login'],
         'Przeglądarka ostrzeże o certyfikacie, bo Raspberry Pi wystawia go samo. Wybierz „Zaawansowane” i „Przejdź dalej”.', '',
         'Zostały dwie rzeczy, które wymagają Twoich kont: klucz TMDB i Ex-Torrenty. Otwórz panel na komputerze, a BAKAJ poprowadzi Cię krok po kroku.']
    if pominiete:
        t += ['', 'POMINIĘTO: ' + ', '.join(pominiete) + '.']
        if 'Ustawienia Jellyfina i konta' in pominiete:
            t += ['Otwórz Jellyfina, przejdź jego kreator i dodaj biblioteki z folderów /media/…:', *('  /media/%s: %s' % (x['cel'], x['tytul']) for x in o['foldery']),
                  'Potem połącz go w panelu: Ustawienia, Integracje, Jellyfin.']
    for l in t:
        pisz(l)
    info('\n'.join(t))
    if pytanie('Uruchomić Raspberry Pi ponownie?\n\nJest to potrzebne, żeby wszystko działało' + (' i BAKAJ pokazał się na telewizorze.' if telewizor else '.'), 'Uruchom ponownie', 'Później'):
        sh('systemctl', 'reboot', root=True, wolno=True)


def bez_kolejki():
    if [n for n in os.listdir(PANEL + '/kolejka') if n[0] != '.']:
        raise Blad('BAKAJ kopiuje teraz filmy. Poczekaj, aż skończy, i spróbuj ponownie.')


def aktualizuj():
    """Nowe pliki programu i pomocnicy; ustawienia, konta, filmy i kontenery zostaja. Gdy panel nie ruszy, wraca poprzednia wersja."""
    o, stara, nowa = {'telewizor': bool(znacznik().get('telewizor'))}, wersja(PANEL), wersja(os.path.join(ZRODLO, 'panel'))
    if not pytanie('Zainstalowana wersja: %s\nWersja w instalatorze: %s\n\nProgram zostanie wgrany od nowa. Filmy, konta i ustawienia zostają.' % (stara, nowa), 'Dalej', 'Przerwij'):
        raise Koniec
    bez_kolejki()
    a, kopia = aktualizator(), os.path.join(BAZA, 'kopia-programu-%s.tar.gz' % datetime.datetime.now().strftime('%Y%m%d-%H%M%S'))

    def pliki(_):
        uzytkownika('stop', 'media-panel', wolno=True)
        if not os.path.exists(kopia):
            with tarfile.open(kopia, 'w:gz') as t:
                for n in a.wszystkie(PANEL):
                    t.add(a.gdzie(PANEL, n), n)
        program()

    def panel(o):
        k_panel(o)
        try:
            odpowiada_panel()
        except Blad:
            pisz('   Nowa wersja nie działa, przywracam poprzednią.')
            with tarfile.open(kopia) as t:
                t.extractall(PANEL, filter='data')
            uzytkownika('restart', 'media-panel')
            raise
    kroki = [('Programy systemowe', k_pakiety, False, 6), ('Pliki BAKAJ', pliki, False, 1), ('Panel BAKAJ', panel, False, 3)]
    wykonaj(kroki + ([('Telewizor i pilot', k_telewizor, True, 1)] if o['telewizor'] else []), o)
    info('BAKAJ działa w wersji %s.\n\nPoprzednia wersja programu jest w pliku:\n%s' % (nowa, kopia), 'Zamknij')


def odinstaluj():
    if not pytanie('Usunąć BAKAJ, Jellyfina i qBittorrenta?\n\nFilmy na dysku zostaną. Ustawienia i konta zostaną w folderze media-server-odinstalowano, który możesz potem usunąć.',
                   'Odinstaluj', 'Przerwij', False):
        raise Koniec
    for u in ('jam-kiosk', 'jam-pilot', 'media-panel'):
        uzytkownika('disable', '--now', u, wolno=True)
        with contextlib.suppress(OSError):
            os.unlink(JEDNOSTKI + '/' + u + '.service')
    uzytkownika('daemon-reload', wolno=True)
    for n in ('jam-kiosk', 'jam-pilot'):
        with contextlib.suppress(OSError):
            os.unlink(BIN + '/' + n)
    zostaje = [l for l in sh('crontab', '-l', wolno=True).splitlines() if 'codziennie.py' not in l and not l.startswith('no crontab')]
    sh('crontab', '-', wejscie=''.join(l + '\n' for l in zostaje))
    compose('down', wolno=True, opis='Zatrzymuję kontenery')
    for plik, opis in reversed(POMOCNICY):
        sh('sh', os.path.join(PANEL, plik), 'usun', root=True, wolno=True, opis='Usuwam: ' + opis)
    smb = '/etc/samba/smb.conf'
    if os.path.exists(smb + '.przed-bakaj'):
        sh('mv', smb + '.przed-bakaj', smb, root=True)
        sh('systemctl', 'restart', 'smbd', root=True, wolno=True)
    sh('rm', '-f', '/etc/systemd/system/docker.service.d/bakaj.conf', root=True)
    sh('systemctl', 'daemon-reload', root=True)
    cel = BAZA + '-odinstalowano-' + datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    os.rename(BAZA, cel)
    info('BAKAJ jest odinstalowany.\n\nFilmy zostały na dysku. Ustawienia: %s\nKlucze i hasła do usług: %s\n\nDocker i programy systemowe zostały, bo mogą ich używać inne programy.' % (cel, TAJNE), 'Zamknij')


def main():
    sprawdz_system()
    uprawnienia()
    if not shutil.which('whiptail'):
        sh('apt-get', 'install', '-y', 'whiptail', root=True)
    dysk.wczytaj(os.path.join(ZRODLO, 'panel'))
    z = znacznik()
    if z is None and os.path.exists(BAZA):
        raise Blad('Folder %s już istnieje i nie utworzył go ten instalator. Nic nie zmieniono. Jeśli nie jest potrzebny, zmień jego nazwę.' % BAZA)
    if z and z.get('gotowe'):
        opcje = [('aktualizuj', 'Zaktualizuj lub napraw program'), ('odinstaluj', 'Odinstaluj'), ('koniec', 'Zamknij')]
        tekst = 'BAKAJ jest już zainstalowany (wersja %s). Co zrobić?' % wersja(PANEL)
    else:
        opcje = [('tv', 'Pełna instalacja z telewizorem (zalecana)'), ('serwer', 'Tylko serwer, bez telewizora'), ('koniec', 'Zamknij')]
        tekst = ('Witaj w instalatorze BAKAJ %s.\n\n' % wersja(os.path.join(ZRODLO, 'panel')) +
                 ('Poprzednia instalacja nie została dokończona. Wybierz ten sam wariant i odpowiedz na pytania jeszcze raz.' if z else
                  'Przygotuj zewnętrzny dysk na filmy. Instalator najpierw zada kilka pytań, a potem zrobi resztę sam.'))
    co = wybor(tekst, opcje, 'Zamknij')
    if co in (None, 'koniec'):
        raise Koniec
    if co != 'odinstaluj':
        sprawdz_internet()
    {'tv': lambda: instaluj(True), 'serwer': lambda: instaluj(False), 'aktualizuj': aktualizuj, 'odinstaluj': odinstaluj}[co]()


if __name__ == '__main__':
    os.umask(0o022)
    try:
        okna.log('\n==== %s ====' % datetime.datetime.now().strftime('%F %T'))
        main()
    except (Koniec, KeyboardInterrupt):
        sys.exit('\nPrzerwano. Instalator można uruchomić ponownie.')
    except Blad as e:
        okna.log('BLAD: %s' % e)
        sys.exit('\nBŁĄD: %s\nSzczegóły: %s' % (e, okna.LOG))
