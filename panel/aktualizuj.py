"""Podmienia pliki panelu i restartuje go. Uruchamia to aktualizacja.py jako osobna usluge, zeby przetrwalo restart panelu.
Uzycie: aktualizuj.py FOLDER_PANELU FOLDER_Z_NOWYMI KATALOG_AKTUALIZACJI USLUGA KOPIA_USTAWIEN
Gdy nowa wersja sie nie uruchomi, wracaja stare pliki. Tylko biblioteka standardowa, bez modulow panelu.

Tu jest tez jedyna lista tego, co nalezy do programu (NAZWA, FOLDERY, ADMIN). Korzystaja z niej aktualizacja.py i tools/paczka.py.
Sciezki sa wzgledne, zawsze z ukosnikiem, np. assets/logo.webp albo bakaj/core/pliki.py."""
import ast, html, json, os, pathlib, re, shutil, ssl, subprocess, sys, tempfile, time, urllib.error, urllib.request

ILE_KOPII = 5
ILE_LOGU = 200
FOLDERY = ('assets', 'bakaj')  # innych folderow (dane, kolejka, qBittorrent, stare kopie) aktualizacja nigdy nie rusza
NAZWA = re.compile(r'[a-z][a-z0-9_-]{0,40}\.(?:py|sh)|panel\.html|telewizor\.lua'
                   r'|assets/[a-z0-9][a-z0-9_-]{0,60}\.(?:png|webp|jpg|svg|mp4|woff2)'
                   r'|bakaj/(?:[a-z][a-z0-9_]{0,40}/){0,4}(?:__init__|[a-z][a-z0-9_]{0,40})\.py')
ADMIN = {'udzialy-root.py', 'siec-root.py', 'siec-komendy.sh', 'udzialy-instaluj.sh', 'siec-instaluj.sh', 'akt-root.py', 'akt-instaluj.sh', 'woluminy-root.py', 'woluminy-instaluj.sh',
         'szyfr-root.py', 'szyfr-instaluj.sh'}  # dzialaja z prawami administratora
# Pliki programu, ktorych nowa wersja juz nie ma. Aktualizacja usuwa z panelu tylko te z listy, a kopia zapasowa je zachowuje.
USUNIETE = ('diagnoza.py', 'smb-root.py', 'smb-instaluj.sh', 'dyski-root.py', 'dyski-instaluj.sh', 'nosniki-root.py', 'nosniki-instaluj.sh', 'partycje-root.py', 'partycje-instaluj.sh', 'assets/bakaj-intro-v1.mp4', 'unifi.py')


def wszystkie(folder):
    """Sciezki plikow programu w folderze. Dowiazania sa pomijane."""
    w = os.listdir(folder)
    for f in FOLDERY:
        if not os.path.islink(os.path.join(folder, f)):
            for d, podfoldery, nazwy in os.walk(os.path.join(folder, f)):
                w += [os.path.relpath(os.path.join(d, n), folder).replace(os.sep, '/') for n in nazwy]
    return sorted(n for n in w if NAZWA.fullmatch(n) and os.path.isfile(gdzie(folder, n)) and not os.path.islink(gdzie(folder, n)))


def pliki(folder):
    return [n for n in wszystkie(folder) if n not in ADMIN]


def do_usuniecia(tu, nowe):
    """Pliki z listy USUNIETE nowej wersji, ktore sa w panelu. Liste czyta bez uruchamiania kodu; starsze wersje jej nie maja."""
    try:
        drzewo = ast.parse(czytaj(gdzie(nowe, 'aktualizuj.py')))
        lista = next(ast.literal_eval(x.value) for x in drzewo.body if isinstance(x, ast.Assign) and getattr(x.targets[0], 'id', '') == 'USUNIETE')
    except (OSError, SyntaxError, ValueError, StopIteration):
        return []
    zostaja = set(pliki(nowe))
    return [n for n in pliki(tu) if n in lista and n not in zostaja]


def gdzie(folder, n):
    return os.path.join(folder, *n.split('/'))


def zapisz(p, b, wzor=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + '.nowy'
    with open(tmp, 'wb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    if wzor and os.path.exists(wzor):
        shutil.copymode(wzor, tmp)
    else:
        os.chmod(tmp, 0o755 if p.endswith('.sh') else 0o644)
    os.replace(tmp, p)


def czytaj(p):
    with open(p, 'rb') as f:
        return f.read()


def blad_js(strony, folder):
    """Skladnia skryptow stron w Chromium bez okna; skrypty nie sa uruchamiane. Zwraca opis bledu, '' albo None, gdy nie dalo sie sprawdzic."""
    prog = shutil.which('chromium') or shutil.which('chromium-browser')
    if not prog:
        return None
    kod = [s for b in strony for s in re.findall(r'<script[^>]*>(.*?)</script>', b.decode('utf-8', 'replace'), re.S)]
    p = os.path.join(folder, 'skladnia.html')
    with open(p, 'w', encoding='utf-8') as f:
        f.write('<!doctype html><meta charset="utf-8"><pre id="w"></pre><script>let z="";for(const s of %s)try{new Function(s)}catch(e){z=z||String(e.message)}'
                'document.getElementById("w").textContent="WYNIK"+z+"KONIEC"</script>' % json.dumps(kod).replace('<', '\\u003c'))
    try:
        r = subprocess.run([prog, '--headless=new', '--disable-gpu', '--no-first-run', '--password-store=basic', '--user-data-dir=' + os.path.join(folder, 'profil'),
                            '--dump-dom', pathlib.Path(p).as_uri()], capture_output=True, timeout=45)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'<pre id="w">WYNIK(.*?)KONIEC</pre>', r.stdout.decode('utf-8', 'replace'), re.S)
    return html.unescape(m[1])[:200] if m else None


def blad_lua(plik, folder):
    """Skladnia przyciskow odtwarzacza. mpv tylko wczytuje plik (loadfile), nie uruchamia go."""
    if not os.path.isfile(plik) or not shutil.which('mpv'):
        return None
    p = os.path.join(folder, 'skladnia.lua')
    with open(p, 'w', encoding='utf-8') as f:
        f.write("mp.add_timeout(0, function() mp.commandv('quit', loadfile(%s) and '20' or '21') end)\n" % json.dumps(plik))
    try:
        r = subprocess.run(['mpv', '--no-config', '--load-scripts=no', '--idle=yes', '--force-window=no', '--vo=null', '--ao=null', '--no-terminal', '--script=' + p],
                           stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return {20: '', 21: 'błąd składni w telewizor.lua'}.get(r.returncode)


class Aktualizacja:
    def __init__(self, tu, nowe, katalog, usluga, ustawienia=''):
        self.tu, self.nowe, self.katalog, self.usluga, self.ustawienia = tu, nowe, katalog, usluga, ustawienia
        self.kopie = os.path.join(katalog, 'kopie')
        try:  # numer, wersje i dotychczasowy log wpisal panel (aktualizacja.py)
            self.w = json.loads(czytaj(os.path.join(katalog, 'wynik.json')))
            self.w['log'] = list(self.w.get('log') or [])
        except (OSError, ValueError, AttributeError, TypeError):
            self.w = {'log': []}

    def powiedz(self, stan, tekst, krok=None, ulamek=None):
        """Zapisuje stan dla strony. krok jest jednym z KROKI w web/desktop/js/aktualizacja-panelu.js; bez niego zostaje poprzedni."""
        if tekst != self.w.get('tekst') or not self.w['log']:
            print(stan, tekst, flush=True)
            self.w['log'] = (self.w['log'] + [{'t': int(time.time()), 'tekst': tekst}])[-ILE_LOGU:]
        self.w.update(stan=stan, tekst=tekst, kiedy=time.time(), krok=krok or self.w.get('krok', ''), ulamek=ulamek)
        zapisz(os.path.join(self.katalog, 'wynik.json'), json.dumps(self.w, ensure_ascii=False).encode())

    def proba(self):
        """Wczytuje nowa wersje w osobnym folderze i procesie. Zwraca opis bledu albo ''."""
        with tempfile.TemporaryDirectory(dir=self.katalog, ignore_cleanup_errors=True) as t:
            kod = os.path.join(t, 'kod')
            os.makedirs(kod)
            os.mkdir(os.path.join(t, 'dane'))
            zbedne = do_usuniecia(self.tu, self.nowe)
            for folder in (self.tu, self.nowe):
                for n in pliki(folder):
                    if not n.startswith('assets/') and n not in zbedne:
                        os.makedirs(os.path.dirname(gdzie(kod, n)), exist_ok=True)
                        shutil.copyfile(gdzie(folder, n), gdzie(kod, n))
            try:
                r = subprocess.run([sys.executable, '-c', "import panel; assert panel.Strona and panel.POST and panel.GET; "
                                    "open('../angielska.html', 'wb').write(panel.jezyk.strona('panel.html'))"], cwd=kod, timeout=60,
                                   env=dict(os.environ, PANEL_DANE=os.path.join(t, 'dane'), PANEL_TAJNE=os.path.join(t, 'dane')), capture_output=True, text=True)
            except subprocess.TimeoutExpired:
                return 'program się zawiesił'
            if r.returncode:
                return (r.stderr.strip().splitlines() or ['nieznany błąd'])[-1][:200]
            js = blad_js([czytaj(os.path.join(kod, 'panel.html')), czytaj(os.path.join(t, 'angielska.html'))], t)
            lua = blad_lua(os.path.join(kod, 'telewizor.lua'), t)
            for co, w in (('strony', js), ('telewizor.lua', lua)):
                if w is None:
                    print('nie sprawdzono skladni: ' + co, file=sys.stderr, flush=True)
            return 'skrypt strony: ' + js if js else lua or ''

    def systemctl(self, *a):
        return subprocess.run(['systemctl', '--user', *a], capture_output=True, text=True, timeout=120)

    def restart(self):
        self.systemctl('reset-failed', self.usluga)
        return self.systemctl('restart', self.usluga).returncode == 0

    def dziala(self, sekund=45):
        """Panel odpowiada przez 8 sekund z rzedu jako ten sam proces, wysyla strone z dysku, a bez logowania odmawia dostepu."""
        strona = czytaj(os.path.join(self.tu, 'panel.html'))
        m = re.search(rb'^PORT = (\d+)', czytaj(os.path.join(self.tu, 'panel.py')), re.M)
        adres = 'https://127.0.0.1:%s' % (m[1].decode() if m else '8090')
        tls = ssl.create_default_context()  # ten sam komputer i wlasny certyfikat panelu
        tls.check_hostname, tls.verify_mode = False, ssl.CERT_NONE
        siec = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=tls))
        koniec, pid, od = time.monotonic() + sekund, None, 0
        while time.monotonic() < koniec:
            time.sleep(1)
            p = self.systemctl('show', '-p', 'MainPID', '--value', self.usluga).stdout.strip()
            try:
                with siec.open(adres + '/', timeout=5) as r:
                    ok = r.status == 200 and r.read() == strona
                try:
                    siec.open(adres + '/api/stan', timeout=10).close()
                    ok = False  # bez logowania nie wolno wpuscic
                except urllib.error.HTTPError as e:
                    ok = ok and e.code == 401
            except (OSError, ValueError):
                ok = False
            if not ok or p in ('', '0'):
                pid = None
            elif p != pid:
                pid, od = p, time.monotonic()
            elif time.monotonic() - od >= 8:
                return True
        return False

    def kopia(self):
        cel = os.path.join(self.kopie, time.strftime('%Y%m%d-%H%M%S'))
        os.makedirs(cel, mode=0o700)
        for n in pliki(self.tu):
            os.makedirs(os.path.dirname(gdzie(cel, n)), exist_ok=True)
            shutil.copy2(gdzie(self.tu, n), gdzie(cel, n))
        return cel

    def przytnij(self):
        for n in sorted(n for n in os.listdir(self.kopie) if re.fullmatch(r'\d{8}-\d{6}', n))[:-ILE_KOPII]:
            shutil.rmtree(os.path.join(self.kopie, n), ignore_errors=True)

    def podmien(self, skad, usun=(), postep=None):
        lista = pliki(skad)
        for i, n in enumerate(lista):
            if postep and i % 20 == 0:
                postep(i / len(lista))
            cel = gdzie(self.tu, n)
            b = czytaj(gdzie(skad, n))
            if not os.path.exists(cel) or czytaj(cel) != b:
                zapisz(cel, b, cel)
        for n in usun:
            if os.path.exists(gdzie(self.tu, n)):
                os.remove(gdzie(self.tu, n))
            while '/' in n:  # puste foldery po usunietych plikach
                n = n.rpartition('/')[0]
                shutil.rmtree(os.path.join(gdzie(self.tu, n), '__pycache__'), ignore_errors=True)
                try:
                    os.rmdir(gdzie(self.tu, n))
                except OSError:
                    break

    def cofnij(self, kopia, dodane, powod):
        self.powiedz('trwa', '%s Wracam do poprzedniej wersji…' % powod)
        try:
            self.podmien(kopia, dodane)
            self.restart()
            ok = self.dziala()
            if not ok and self.ustawienia:  # nowa wersja mogla zmienic bazy tak, ze stara ich nie czyta
                self.systemctl('stop', self.usluga)
                r = subprocess.run([sys.executable, '-c', 'import sys, kopia; kopia.cofnij_teraz(sys.argv[1])', self.ustawienia], cwd=self.tu, timeout=120, capture_output=True, text=True)
                print('ustawienia: %s' % (r.stderr.strip()[-300:] or 'przywrocone'), file=sys.stderr, flush=True)
                self.restart()
                ok = self.dziala()
        except Exception as e:
            print('cofanie: %r' % e, file=sys.stderr, flush=True)
            ok = False
        if ok:
            self.powiedz('cofnieto', '%s Panel sam wrócił do poprzedniej wersji.' % powod)
        else:
            self.powiedz('blad', '%s Powrót do poprzedniej wersji też się nie udał. Stare pliki są w folderze %s.' % (powod, kopia))
        return 1

    def wykonaj(self):
        self.powiedz('trwa', 'Uruchamiam nową wersję na próbę…', 'weryfikacja')
        blad = self.proba()
        if blad:
            self.powiedz('blad', 'Nowa wersja nie uruchamia się, więc nic nie zmieniono. Szczegóły: %s' % blad)
            return 1
        self.powiedz('trwa', 'Zapisuję kopię obecnej wersji…', 'kopia')
        kopia = self.kopia()
        dodane = [n for n in pliki(self.nowe) if not os.path.exists(gdzie(self.tu, n))]
        try:
            self.podmien(self.nowe, do_usuniecia(self.tu, self.nowe), lambda u: self.powiedz('trwa', 'Podmieniam pliki…', 'wgrywanie', u))
        except OSError as e:
            return self.cofnij(kopia, dodane, 'Nie udało się zapisać plików (%s).' % (e.strerror or 'błąd dysku'))
        self.powiedz('trwa', 'Uruchamiam panel ponownie…', 'restart')
        if not self.restart() or not self.dziala():
            return self.cofnij(kopia, dodane, 'Nowa wersja nie uruchomiła się prawidłowo.')
        self.powiedz('ok', 'Panel został zaktualizowany i działa.')
        self.przytnij()
        return 0


if __name__ == '__main__':
    os.umask(0o022)
    a = Aktualizacja(*sys.argv[1:6])
    try:
        kod = a.wykonaj()
    except Exception as e:
        print('aktualizacja: %r' % e, file=sys.stderr, flush=True)
        a.powiedz('blad', 'Aktualizacja przerwana przez nieoczekiwany błąd (%s). Sprawdź panel, a w razie problemów przywróć kopię.' % type(e).__name__)
        kod = 1
    sys.exit(kod)
