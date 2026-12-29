#!/usr/bin/python3 -I
"""Pomocnik panelu mediow (root): instaluje aktualizacje. Przyjmuje tylko nazwe jednej ze stalych czynnosci.

Kontenery uruchamia z zatwierdzonej kopii compose.yaml (LIB), bo oryginal moze zmienic zwykly uzytkownik.
Dane kontenerow czyta i zapisuje jako wlasciciel, nie jako root.
"""
import fcntl, json, os, re, shutil, subprocess, sys, time, urllib.error, urllib.request

WLASCICIEL = 'hartall'
FOLDER = '/home/hartall/media-server'
PROJEKT = 'media-server'
LIB = '/usr/local/lib/panel-akt'
DANE = '/var/lib/panel-akt'
BLOKADA = '/run/panel-akt.lock'
JA = '/usr/local/sbin/panel-akt'
JEDNOSTKA = 'panel-akt-praca'
WYDANIE = 'trixie'
BOOT = '/boot/firmware'
SRODOWISKO = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8', 'HOME': '/root', 'DEBIAN_FRONTEND': 'noninteractive',
              'APT_LISTCHANGES_FRONTEND': 'none', 'NEEDRESTART_MODE': 'l'}
# nazwa, folder w FOLDER, podfolder z danymi, adres do sprawdzenia, ile sekund na start
USLUGI = {'jellyfin': ('Jellyfin', 'jellyfin', 'config', 'http://127.0.0.1:8096/health', 1800),
          'qbittorrent': ('qBittorrent', 'qbittorrent', 'qBittorrent', 'http://127.0.0.1:8080/', 240)}
CZYNNOSCI = ('system', 'jellyfin', 'qbittorrent', 'cofnij-jellyfin', 'cofnij-qbittorrent', 'dokoncz')
APT = ['apt-get', '-o', 'DPkg::Lock::Timeout=300', '-o', 'APT::Update::Error-Mode=any']
biezace = {}


class Blad(Exception):
    pass


def uruchom(*a, wolno=False, timeout=120, **k):
    try:
        r = subprocess.run(a, capture_output=True, text=True, timeout=timeout, env=SRODOWISKO, cwd='/', stdin=k.pop('stdin', subprocess.DEVNULL), **k)
    except subprocess.TimeoutExpired:
        raise Blad('Polecenie „%s” trwało zbyt długo.' % a[0])
    if r.returncode and not wolno:
        print('%s -> %d: %s' % (' '.join(a), r.returncode, (r.stderr or r.stdout).strip()[-1500:]), file=sys.stderr, flush=True)
        raise Blad('%s: %s' % (a[0], ((r.stderr or r.stdout).strip().splitlines() or ['błąd'])[-1][-200:]))
    return r.stdout.strip()


def jako_wlasciciel(*a, **k):
    return uruchom('runuser', '-u', WLASCICIEL, '--', *a, **k)


def zapisz(p, d):
    with open(p + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(d, f, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(p + '.tmp', 0o644)
    os.replace(p + '.tmp', p)


def wczytaj(p):
    try:
        with open(p, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def wynik():
    return wczytaj(DANE + '/wynik.json')


def krok(tekst, stan='trwa', **x):
    biezace.update(x, stan=stan, tekst=tekst, kiedy=time.time())
    zapisz(DANE + '/wynik.json', biezace)
    print(stan, tekst, flush=True)


# ---------- kontenery ----------
def compose(*a, **k):
    return uruchom('docker', 'compose', '-p', PROJEKT, '--project-directory', FOLDER, '-f', LIB + '/compose.yaml', '--env-file', LIB + '/pusty.env', *a, **k)


def sprawdz_compose():
    try:
        with open(os.open(FOLDER + '/compose.yaml', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f:
            obecny = f.read(200000)
        with open(LIB + '/compose.yaml', 'rb') as f:
            zgodny = f.read() == obecny
    except OSError:
        zgodny = False
    if not zgodny:
        raise Blad('Plik compose.yaml zmienił się od włączenia aktualizacji. Uruchom polecenie włączające jeszcze raz.')


def kontener(u):
    k = compose('ps', '-a', '-q', u).split()
    if len(k) != 1:
        raise Blad('Nie ma kontenera %s.' % USLUGI[u][0])
    return k[0]


def pytaj(url):
    """(kod, tresc) albo (0, '')."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=5) as r:
            return r.status, r.read(5000).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        return e.code, ''
    except (OSError, ValueError):
        return 0, ''


def odpowiada(u):
    kod, tresc = pytaj(USLUGI[u][3])
    return kod == 200 and (u != 'jellyfin' or tresc.strip() == 'Healthy')


def zdrowy(u, przerwa=3):
    """Czeka, az program odpowie 4 razy z rzedu. Migracja bazy moze trwac, wiec czeka dlugo, o ile kontener zyje."""
    k, koniec, dobrze = kontener(u), time.monotonic() + USLUGI[u][4], 0
    while time.monotonic() < koniec:
        stan, restarty = uruchom('docker', 'inspect', '-f', '{{.State.Status}} {{.RestartCount}}', k).split()
        if stan in ('exited', 'dead') or int(restarty) >= 3:
            return False
        dobrze = dobrze + 1 if odpowiada(u) else 0
        if dobrze >= 4:
            return True
        time.sleep(przerwa)
    return False


def wersja(u):
    if u == 'jellyfin':
        try:
            return str(json.loads(pytaj('http://127.0.0.1:8096/System/Info/Public')[1])['Version'])[:30]
        except (ValueError, KeyError, TypeError):
            return ''
    e = uruchom('docker', 'inspect', '-f', '{{index .Config.Labels "org.opencontainers.image.version"}}', kontener(u), wolno=True)
    m = re.match(r'v?(\d+(\.\d+)+)', e)
    return m[1] if m else ''


def wstan(u):
    compose('up', '-d', '--no-deps', '--no-build', '--pull', 'never', u, timeout=300)


def miejsce(bajtow):
    if shutil.disk_usage(DANE).free < bajtow:
        raise Blad('Za mało miejsca na karcie systemowej. Potrzeba co najmniej %d GB.' % -(-bajtow // 10**9))


def sciezki(u):
    p = os.path.join(FOLDER, USLUGI[u][1], USLUGI[u][2])
    return p, p + '.przywracane', p + '.odlozone'


def kopia(u, opis):
    """Dane zatrzymanego kontenera do pliku dostepnego tylko dla roota."""
    d, nowa = os.path.join(DANE, u), os.path.join(DANE, u, 'nowa.tar')
    os.makedirs(d, mode=0o755, exist_ok=True)
    with open(os.open(nowa, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'wb') as f:
        r = subprocess.run(['runuser', '-u', WLASCICIEL, '--', 'tar', '-C', os.path.join(FOLDER, USLUGI[u][1]), '-cf', '-', USLUGI[u][2]],
                           stdout=f, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, env=SRODOWISKO, cwd='/', timeout=3600)
        f.flush()
        os.fsync(f.fileno())
    if r.returncode or len(uruchom('tar', '-tf', nowa, timeout=1800).splitlines()) < 2:
        os.remove(nowa)
        raise Blad('Nie udało się zrobić kopii danych %s.' % USLUGI[u][0])
    os.replace(nowa, d + '/kopia.tar')
    zapisz(d + '/opis.json', opis)


def przywroc_dane(u):
    """Obecne dane odklada obok, zamiast je kasowac. Mozna powtorzyc po przerwaniu."""
    p, tymcz, odlozone = sciezki(u)
    jako_wlasciciel('rm', '-rf', '--', tymcz, timeout=600)
    jako_wlasciciel('mkdir', '--', tymcz)
    with open(os.path.join(DANE, u, 'kopia.tar'), 'rb') as f:
        jako_wlasciciel('tar', '-C', tymcz, '--strip-components=1', '-xpf', '-', stdin=f, timeout=3600)
    if os.path.isdir(p):
        jako_wlasciciel('rm', '-rf', '--', odlozone, timeout=600)
        jako_wlasciciel('mv', '-T', '--', p, odlozone)
    jako_wlasciciel('mv', '-T', '--', tymcz, p)
    jako_wlasciciel('sync')


def cofnij(u):
    o = wczytaj(os.path.join(DANE, u, 'opis.json'))
    if not o.get('obraz') or not os.path.exists(os.path.join(DANE, u, 'kopia.tar')):
        raise Blad('Nie ma zapisanej poprzedniej wersji %s.' % USLUGI[u][0])
    uruchom('docker', 'image', 'inspect', '-f', '{{.Id}}', o['obraz'])  # zanim cokolwiek zatrzyma
    krok('Przywracam poprzednią wersję %s razem z jej danymi…' % USLUGI[u][0], co=u, etap='cofanie')
    compose('stop', '-t', '60', u, timeout=180)
    przywroc_dane(u)
    uruchom('docker', 'tag', o['obraz'], o['nazwa'])
    wstan(u)
    if not zdrowy(u):
        return False
    zapisz(os.path.join(DANE, u, 'opis.json'), dict(o, uzyta=True))
    return True


def aktualizuj(u):
    nazwa = USLUGI[u][0]
    sprawdz_compose()
    p = sciezki(u)[0]
    rozmiar = int(jako_wlasciciel('du', '-sb', '--', p, timeout=600).split()[0])
    miejsce(3 * 10**9 + 2 * rozmiar)
    k = kontener(u)
    stary, obraz = uruchom('docker', 'inspect', '-f', '{{.Image}} {{.Config.Image}}', k).split()
    przed = wersja(u)
    if not odpowiada(u):
        raise Blad('%s teraz nie działa prawidłowo, więc aktualizacja jest zbyt ryzykowna. Nic nie zmieniono.' % nazwa)
    krok('Pobieram nową wersję %s…' % nazwa, co=u, etap='pobieranie', obraz=stary, nazwa=obraz)
    try:
        compose('pull', u, timeout=3600)
        nowy = uruchom('docker', 'image', 'inspect', '-f', '{{.Id}}', obraz)
        if nowy == stary:
            return krok('Masz już najnowszą wersję %s%s.' % (nazwa, ' (%s)' % przed if przed else ''), 'ok')
        krok('Zatrzymuję %s i robię kopię danych…' % nazwa, etap='kopia')
        compose('stop', '-t', '60', u, timeout=180)
        jako_wlasciciel('rm', '-rf', '--', sciezki(u)[2], timeout=600)
        kopia(u, {'obraz': stary, 'nazwa': obraz, 'wersja': przed, 'kiedy': time.time()})
        uruchom('docker', 'tag', stary, 'panel-akt/%s:poprzednia' % u)  # zeby sprzatanie Dockera go nie usunelo
    except Exception as e:
        uruchom('docker', 'tag', stary, obraz, wolno=True)
        compose('start', u, wolno=True, timeout=180)
        raise e if isinstance(e, Blad) else Blad('Aktualizacja %s nie ruszyła: %s. Działa poprzednia wersja.' % (nazwa, type(e).__name__))
    krok('Uruchamiam nową wersję %s. Porządkowanie bazy może potrwać…' % nazwa, etap='nowa')
    try:
        wstan(u)
        ok = zdrowy(u)
    except Exception as e:
        print('nowa wersja: %r' % e, file=sys.stderr, flush=True)
        ok = False
    if ok:
        po = wersja(u)
        return krok('Zaktualizowano %s%s.' % (nazwa, ' z %s do %s' % (przed, po) if przed and po and przed != po else ''), 'ok')
    if cofnij(u):
        return krok('Nowa wersja %s nie uruchomiła się prawidłowo. Przywrócono poprzednią razem z danymi.' % nazwa, 'cofnieto')
    raise Blad('Nowa wersja %s nie zadziałała, a poprzednia nie odpowiada. Dane sprzed aktualizacji są w %s/%s.' % (nazwa, DANE, u))


# ---------- system ----------
def wydanie_ok():
    with open('/etc/os-release', encoding='utf-8') as f:
        if 'VERSION_CODENAME=%s\n' % WYDANIE not in f.read():
            return False
    r = set(uruchom('apt-get', 'indextargets', '--format', '$(RELEASE)').split())
    return bool(r) and all(x == WYDANIE or x.startswith(WYDANIE + '-') for x in r)


def system():
    miejsce(3 * 10**9)
    if os.path.isdir(BOOT) and shutil.disk_usage(BOOT).free < 100 * 10**6:
        raise Blad('Na partycji startowej jest mniej niż 100 MB wolnego miejsca.')
    if not wydanie_ok():
        raise Blad('Źródła pakietów wskazują inne wydanie niż Debian 13. Panel nie robi przejścia na nowe wydanie.')
    krok('Pobieram listę pakietów…', co='system', etap='lista')
    uruchom('dpkg', '--configure', '-a', timeout=1800)
    uruchom(*APT, 'update', timeout=600)
    plan = uruchom(*APT, '-s', '--with-new-pkgs', 'upgrade', timeout=300).splitlines()
    if any(l.startswith('Remv ') for l in plan):
        raise Blad('Ta aktualizacja wymagałaby usunięcia części programów, więc jej nie zainstalowano.')
    ile = sum(l.startswith('Inst ') for l in plan)
    if not ile:
        return krok('System jest już aktualny.', 'ok')
    dzialaly = [u for u in USLUGI if odpowiada(u)]
    krok('Pobieram pakiety: %d…' % ile)
    uruchom(*APT, '-y', '-d', '--with-new-pkgs', 'upgrade', timeout=7200)
    krok('Instaluję pakiety: %d. Nie wyłączaj Raspberry Pi…' % ile, etap='instalacja')
    # bez krotkiego limitu: przerwanie dpkg w polowie jest gorsze niz czekanie
    uruchom(*APT, '-y', '--no-remove', '-o', 'Dpkg::Options::=--force-confdef', '-o', 'Dpkg::Options::=--force-confold', '--with-new-pkgs', 'upgrade', timeout=4 * 3600)
    if uruchom('dpkg', '--audit', wolno=True):
        raise Blad('Część pakietów nie jest w pełni skonfigurowana. Szczegóły pokaże w terminalu: sudo dpkg --audit')
    krok('Sprawdzam, czy wszystko działa…', etap='kontrola')
    zle = [USLUGI[u][0] for u in dzialaly if not zdrowy(u)]
    if zle:
        raise Blad('Pakiety zainstalowano, ale nie odpowiada: %s. Uruchom ponownie Raspberry Pi.' % ', '.join(zle))
    krok('Zainstalowano aktualizacje pakietów: %d. Uruchom ponownie Raspberry Pi w dogodnej chwili, żeby wszystkie zaczęły działać.' % ile, 'ok')


def dokoncz():
    """Po zaniku pradu w trakcie aktualizacji."""
    w = wynik()
    if w.get('stan') != 'trwa':
        return
    biezace.update(w)
    u = w.get('co')
    if u not in USLUGI:
        uruchom('dpkg', '--configure', '-a', timeout=4 * 3600)
        return krok('Aktualizacja systemu została przerwana. Pakiety są uporządkowane, uruchom ją jeszcze raz.', 'blad')
    if w.get('etap') in ('nowa', 'cofanie'):
        if not cofnij(u):
            raise Blad('Aktualizacja %s została przerwana, a poprzednia wersja nie odpowiada.' % USLUGI[u][0])
    else:
        if w.get('obraz') and w.get('nazwa'):
            uruchom('docker', 'tag', w['obraz'], w['nazwa'])
        compose('start', u, timeout=180)
    krok('Aktualizacja %s została przerwana. Działa poprzednia wersja.' % USLUGI[u][0], 'cofnieto')


def praca(co):
    with open(BLOKADA, 'w') as b:
        try:
            fcntl.flock(b, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise SystemExit('juz trwa')
        try:
            if co != 'dokoncz':
                biezace.update(co=co.removeprefix('cofnij-'))
            if co == 'dokoncz':
                dokoncz()
            elif co == 'system':
                system()
            elif co in USLUGI:
                aktualizuj(co)
            else:
                u = co.removeprefix('cofnij-')
                sprawdz_compose()
                if not cofnij(u):
                    raise Blad('Przywrócono poprzednią wersję %s, ale nie odpowiada.' % USLUGI[u][0])
                krok('Przywrócono poprzednią wersję %s razem z danymi.' % USLUGI[u][0], 'ok')
        except Exception as e:
            print('blad: %r' % e, file=sys.stderr, flush=True)
            krok(str(e) if isinstance(e, Blad) else 'Nieoczekiwany błąd: %s.' % type(e).__name__, 'blad')


def trwa():
    return uruchom('systemctl', 'is-active', JEDNOSTKA, wolno=True) in ('active', 'activating')


def zlec(co):
    if co not in CZYNNOSCI:
        raise Blad('Nieznana czynność.')
    if trwa():
        raise Blad('Inna aktualizacja jeszcze trwa.')
    stare = wynik()
    if stare.get('stan') == 'trwa' and co != 'dokoncz':
        raise Blad('Najpierw dokończ przerwaną aktualizację.')
    if co != 'dokoncz':
        krok('Zaczynam…', co=co.removeprefix('cofnij-'), etap='start')
    try:
        uruchom('systemd-run', '--quiet', '--collect', '--unit=' + JEDNOSTKA, '--property=Type=exec', JA, 'praca', co)
    except Blad:
        zapisz(DANE + '/wynik.json', stare)
        raise
    return {'ok': 'Aktualizacja ruszyła.' if co in ('system', *USLUGI) else 'Przywracanie ruszyło.'}


def sprawdz():
    """Dla instalatora: czy pomocnik widzi oba kontenery w zatwierdzonym pliku."""
    sprawdz_compose()
    if not wydanie_ok():
        raise Blad('Źródła pakietów nie wskazują Debiana 13.')
    for u in USLUGI:
        kontener(u)
        if not os.path.isdir(sciezki(u)[0]):
            raise Blad('Nie ma folderu %s.' % sciezki(u)[0])


if __name__ == '__main__':
    os.umask(0o022)
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == 'praca' and a[1] in CZYNNOSCI:
        praca(a[1])
    elif a == ['sprawdz']:
        try:
            sprawdz()
        except Blad as e:
            sys.exit(str(e))
    elif not a:
        try:
            d = json.loads(sys.stdin.read(1000))
            w = zlec(d.get('akcja') if isinstance(d, dict) else None)
        except Blad as e:
            w = {'blad': str(e)}
        except Exception as e:
            w = {'blad': 'Nieoczekiwany błąd pomocnika: %s' % type(e).__name__}
        print(json.dumps(w))
    else:
        sys.exit('uzycie: panel-akt praca %s' % '|'.join(CZYNNOSCI))
