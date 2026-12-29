"""Aktualizacja panelu z paczki wgranej przez strone. Paczka to kod, wiec instalacja wymaga ponownego podania hasla.
Tu jest sprawdzanie i kopie; pliki podmienia i panel restartuje osobny program aktualizuj.py."""
import base64, binascii, hashlib, io, json, os, re, shutil, subprocess, sys, tarfile, threading, time, zipfile
import aktualizuj, kopia, telewizor
from aktualizuj import ADMIN, NAZWA, gdzie
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.services import wydania
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
KATALOG = os.path.join(DANE, 'aktualizacja')
NOWE, KOPIE, WYNIK = (os.path.join(KATALOG, n) for n in ('nowe', 'kopie', 'wynik.json'))
USLUGA = os.environ.get('PANEL_USLUGA', 'media-panel')
MAKS_PACZKI, MAKS_PLIKU, MAKS_RAZEM, MAKS_WPISOW = 10_000_000, 8_000_000, 30_000_000, 3000
TEKSTOWE = ('.py', '.sh', '.html', '.lua')
blok = threading.Lock()


def wczytaj_plik(p):
    with open(p, 'rb') as f:
        return f.read()


def lf(n, b):
    """Konce wierszy Windows sa zamieniane tylko w kodzie; grafiki i wideo zostaja bajt w bajt."""
    return b.replace(b'\r\n', b'\n') if n.endswith(TEKSTOWE) else b


def wersja(folder):
    return kopia.wersja(folder)


def starsza(a, b):
    """Czy wersja a jest starsza od b. Nieznana nie jest starsza."""
    l = [[int(x) for x in re.findall(r'\d+', w)] for w in (a, b)]
    return bool(l[0] and l[1] and l[0] < l[1])


def paczka():
    """Obecny kod panelu jako .tar.gz. Bez ustawien, kluczy i certyfikatu."""
    o = io.BytesIO()
    with tarfile.open(fileobj=o, mode='w:gz') as t:
        for n in aktualizuj.wszystkie(TU):
            p = gdzie(TU, n)
            b = wczytaj_plik(p)
            i = tarfile.TarInfo('panel-mediow/' + n)
            i.size, i.mtime, i.mode = len(b), int(os.path.getmtime(p)), 0o755 if n.endswith('.sh') else 0o644
            t.addfile(i, io.BytesIO(b))
    return o.getvalue()


def wpisy(b):
    """(sciezka, rozmiar, funkcja czytajaca) dla zwyklych plikow z zip albo tar.gz."""
    if zipfile.is_zipfile(io.BytesIO(b)):
        z = zipfile.ZipFile(io.BytesIO(b))
        for i in z.infolist():
            if not i.is_dir():
                yield i.filename, i.file_size, lambda i=i: z.open(i)
    else:
        with tarfile.open(fileobj=io.BytesIO(b), mode='r:*') as t:
            for i in t:
                if i.isfile():  # dowiazania i urzadzenia sa pomijane
                    yield i.name, i.size, lambda i=i: t.extractfile(i)


def rozpakuj(b):
    """Pliki panelu z paczki: {sciezka: tresc}. Nic nie trafia na dysk. Sciezki licza sie od folderu, w ktorym jest panel.py."""
    pliki, razem = {}, 0
    czysta = lambda s: '/' + re.sub(r'^(?:\./)+', '', s.replace('\\', '/'))
    try:
        z_panelem = set()
        for ile, (sciezka, _, _) in enumerate(wpisy(b), 1):
            if ile > MAKS_WPISOW:
                raise Blad('W paczce jest za dużo plików. Spakuj tylko folder panelu.')
            folder, _, nazwa = czysta(sciezka).rpartition('/')
            if nazwa == 'panel.py':
                z_panelem.add(folder + '/')
        z_panelem = {f for f in z_panelem if not any(f.startswith(g + 'bakaj/') for g in z_panelem)}  # modul bakaj/.../panel.py to nie drugi panel
        for sciezka, _, otworz in wpisy(b) if len(z_panelem) == 1 else ():
            n, korzen = czysta(sciezka), min(z_panelem)
            if not n.startswith(korzen) or not NAZWA.fullmatch(n[len(korzen):]):
                continue
            with otworz() as f:
                tresc = f.read(MAKS_PLIKU + 1)
            razem += len(tresc)
            if len(tresc) > MAKS_PLIKU or razem > MAKS_RAZEM:
                raise Blad('Paczka po rozpakowaniu jest za duża.')
            pliki[n[len(korzen):]] = lf(n, tresc)
    except Blad:
        raise
    except Exception as e:  # uszkodzone archiwum potrafi zglosic niemal kazdy blad
        print('aktualizacja: %r' % e, file=sys.stderr, flush=True)
        raise Blad('Nie udało się otworzyć paczki. Wgraj plik .tar.gz albo .zip bez hasła.')
    if not z_panelem:
        raise Blad('W paczce nie ma pliku panel.py, więc to nie jest paczka panelu.')
    if len(z_panelem) > 1:
        raise Blad('W paczce są dwa foldery z panelem. Zostaw tylko ten właściwy.')
    if 'panel.html' not in pliki:
        raise Blad('W paczce brakuje pliku panel.html.')
    return pliki


def sprawdz_kod(pliki):
    for n, b in sorted(pliki.items()):
        if n.endswith('.py'):
            if n[:-3] in sys.stdlib_module_names or n == 'bakaj.py':  # bakaj.py zaslonilby folder bakaj
                raise Blad('Plik %s ma nazwę zajętą przez Pythona i zepsułby panel.' % n)
            try:
                compile(b, n, 'exec')
            except (SyntaxError, ValueError) as e:
                raise Blad('Błąd w pliku %s, linia %s. Nic nie zmieniono.' % (n, getattr(e, 'lineno', None) or '?'))
    if b'</html>' not in pliki['panel.html'] and b'</script>' not in pliki['panel.html']:
        raise Blad('Plik panel.html jest niepełny. Nic nie zmieniono.')
    for m in sorted(set(re.findall(rb'assets/[a-z0-9_-]+\.[a-z0-9]+', pliki['panel.html']))):
        n = m.decode()
        if n not in pliki and not os.path.isfile(gdzie(TU, n)):
            raise Blad('Strona używa pliku %s, którego nie ma w paczce. Nic nie zmieniono.' % n)


def numer(pliki):
    h = hashlib.sha256()
    for n in sorted(pliki):
        h.update(n.encode() + b'\0' + hashlib.sha256(pliki[n]).digest())
    return h.hexdigest()[:24]


def porownaj(pliki):
    """Zwraca listy nazw: zmienione, dodane, pominiete (wymagaja administratora i roznia sie)."""
    zmienione, dodane, admin = [], [], []
    for n, b in sorted(pliki.items()):
        p = gdzie(TU, n)
        jest = os.path.isfile(p)
        if jest and lf(n, wczytaj_plik(p)) == b:
            continue
        if n in ADMIN:
            # instalator wpisuje w te pliki nazwe uzytkownika, wiec sama ta roznica sie nie liczy
            if not jest or wczytaj_plik(p) != b.replace(b'hartall', os.path.basename(os.path.expanduser('~')).encode()):
                admin.append(n)
        else:
            (zmienione if jest else dodane).append(n)
    return zmienione, dodane, admin


def wynik():
    w = jsony.wczytaj(WYNIK, {})
    if w.get('stan') == 'trwa' and not 0 <= time.time() - w.get('kiedy', 0) < 520:
        w = dict(w, stan='blad', tekst='Aktualizacja została przerwana. Sprawdź, czy panel działa prawidłowo, a w razie problemów przywróć kopię.')
    return w


def kopie():
    try:
        l = sorted((n for n in os.listdir(KOPIE) if re.fullmatch(r'\d{8}-\d{6}', n)), reverse=True)
    except OSError:
        return []
    return [{'id': n, 'wersja': wersja(os.path.join(KOPIE, n))} for n in l]


def stan(d=None):
    g = wydania.stan()
    nowa = (g.get('wydanie') or {}).get('wersja', '')
    return {'wersja': wersja(TU), 'kopie': kopie(), 'wynik': wynik(), 'github': dict(g, nowsza=starsza(wersja(TU), nowa))}


def z_githuba(d):
    """Pobiera ostatnie wydanie i sprawdza je tak samo jak paczke z pliku. Instaluje dopiero wgraj()."""
    w, b = wydania.pobierz()
    r = przygotuj(b)
    if r['wersja'] != w:
        raise Blad('Paczka z GitHuba ma inny numer wersji niż wydanie. Nic nie zmieniono.')
    return dict(r, repo=wydania.repo())


def sprawdz_github(d):
    wydania.sprawdz(d)
    return stan()


def sprawdz(d):
    try:
        b = base64.b64decode(str(d.get('tresc') or ''), validate=True)
    except (binascii.Error, ValueError):
        raise Blad('Plik dotarł uszkodzony. Spróbuj jeszcze raz.')
    if not b:
        raise Blad('Wybierz paczkę.')
    if len(b) > MAKS_PACZKI:
        raise Blad('Paczka jest za duża (ponad 10 MB).')
    return przygotuj(b)


def przygotuj(b):
    """Sprawdza paczke i odklada jej pliki do folderu NOWE."""
    pliki = rozpakuj(b)
    zmienione, dodane, admin = porownaj(pliki)
    pliki = {n: x for n, x in pliki.items() if n not in ADMIN}
    sprawdz_kod(pliki)
    with blok:
        if wynik().get('stan') == 'trwa':
            raise Blad('Poprzednia aktualizacja jeszcze trwa.')
        os.makedirs(KATALOG, mode=0o700, exist_ok=True)
        shutil.rmtree(NOWE, ignore_errors=True)
        os.mkdir(NOWE, 0o700)
        for n, x in pliki.items():
            os.makedirs(os.path.dirname(gdzie(NOWE, n)), exist_ok=True)
            with open(gdzie(NOWE, n), 'wb') as f:
                f.write(x)
    nowa, obecna = wersja(NOWE), wersja(TU)
    return {'id': numer(pliki), 'wersja': nowa, 'obecna': obecna, 'starsza': starsza(nowa, obecna), 'zmienione': zmienione, 'dodane': dodane, 'usuniete': aktualizuj.do_usuniecia(TU, NOWE), 'admin': admin, 'plikow': len(pliki)}


def wgraj(d, haslo, zajety, zachowaj):
    """haslo() zglasza blad przy zlym hasle, zajety() podaje powod, dla ktorego trzeba poczekac, albo '', zachowaj() zapisuje ustawienia."""
    stara, ident = d.get('kopia'), d.get('id')
    if stara is not None and stara not in [k['id'] for k in kopie()]:
        raise Blad('Nie ma już tej kopii. Odśwież stronę.')
    haslo()
    with blok:
        if wynik().get('stan') == 'trwa':
            raise Blad('Poprzednia aktualizacja jeszcze trwa.')
        if kopia.stan_pliku().get('stan') in ('czeka', 'proba'):
            raise Blad('Trwa przywracanie ustawień. Spróbuj za kilka minut.')
        powod = zajety()
        if powod:
            raise Blad('Nie możesz teraz zainstalować aktualizacji. %s Hasło jest poprawne.' % powod)
        if telewizor.stan({})['gra']:  # odtwarzacz jest procesem panelu, wiec restart by go zamknal
            raise Blad('Na telewizorze trwa film. Spróbuj, gdy się skończy.')
        zrodlo = NOWE if stara is None else os.path.join(KOPIE, stara)
        try:
            pliki = {n: wczytaj_plik(gdzie(zrodlo, n)) for n in aktualizuj.pliki(zrodlo)}
        except OSError:
            pliki = {}
        if 'panel.py' not in pliki or (stara is None and ident != numer(pliki)):
            raise Blad('Paczka zmieniła się od sprawdzenia. Wgraj ją jeszcze raz.')
        ustawienia = zachowaj()
        pomocnik = os.path.join(KATALOG, 'aktualizuj.py')
        shutil.copyfile(os.path.join(TU, 'aktualizuj.py'), pomocnik)  # dziala kopia, bo oryginal moze zostac podmieniony
        jsony.zapisz(WYNIK, {'stan': 'trwa', 'tekst': 'Sprawdzam nową wersję…', 'kiedy': time.time()})
        r = subprocess.run(['systemd-run', '--user', '--quiet', '--collect', '--unit=%s-aktualizacja' % USLUGA, '--property=RuntimeMaxSec=500',
                            sys.executable, pomocnik, TU, zrodlo, KATALOG, USLUGA, ustawienia], capture_output=True, text=True, timeout=30)
        if r.returncode:
            print('aktualizacja: %s' % r.stderr.strip()[:300], file=sys.stderr, flush=True)
            jsony.zapisz(WYNIK, {'stan': 'blad', 'tekst': 'Nie udało się uruchomić aktualizacji. Nic nie zmieniono.', 'kiedy': time.time()})
            raise Blad('Nie udało się uruchomić aktualizacji. Nic nie zmieniono.')
    return 'Aktualizacja ruszyła. Panel za chwilę uruchomi się ponownie.'


GET = {'/api/aktualizacja': stan}
POST = {'/api/aktualizacja-sprawdz': sprawdz, '/api/aktualizacja-github': sprawdz_github, '/api/aktualizacja-pobierz': z_githuba}
