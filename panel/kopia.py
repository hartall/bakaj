"""Kopia ustawien, baz i logow panelu. Z kodu panelu importuje tylko sciezki, bo przywracanie dziala przed ich wczytaniem.

Przywracanie: sprawdzone pliki czekaja w folderze, a panel podmienia je przy starcie (zastosuj). Gdy panel po tym
nie utrzyma sie przez minute w trzech probach, wraca stan zapisany tuz przed przywroceniem."""
import gzip, hashlib, io, json, os, re, shutil, sqlite3, sys, tarfile, tempfile, threading, time
from bakaj.core.sciezki import DANE, TAJNE

TU = os.path.dirname(os.path.abspath(__file__))
KOPIE, NOWE, STAN = (os.path.join(DANE, n) for n in ('kopie', 'przywracanie', 'przywracanie.json'))
GDZIE = {'panel': TU, 'dane': DANE, 'tajne': TAJNE}
WZORY = {'panel': re.compile(r'(?:alerty|alerty-historia|tagi|codziennie|biblioteka-ukryte|speedtest)\.json|(?:codziennie|kopiuj)\.log|pomiary\.db'),
         'dane': re.compile(r'(?!przywracanie\.json|skladniki\.json)[a-z0-9_-]{1,60}\.(?:json|db|sqlite3)|(?:skany|podatnosci)/\d{8}-\d{6}\.json'),
         'tajne': re.compile(r'(?!urzadzenia\.json)[a-z0-9_-]{1,60}\.json|tmdb\.key')}  # bez zapamietanych logowan i certyfikatu
MAGIA = b'PANELKOPIA1\0'
MAKS, MAKS_RAZEM, MAKS_WPISOW, ILE_KOPII, MIN_HASLO = 40_000_000, 300_000_000, 5000, 10, 10
SQLITE = b'SQLite format 3\0'
blok = threading.RLock()


class Zla(Exception):
    pass


def sciezka(arc):
    """Nazwa z kopii -> miejsce na dysku. Wszystko spoza listy dozwolonych jest odrzucane."""
    dzial, _, n = arc.partition('/')
    if dzial not in GDZIE or not WZORY[dzial].fullmatch(n):
        raise Zla('W kopii jest nieznany plik, więc nie pochodzi z tego panelu.')
    return os.path.join(TU if n == 'tmdb.key' else GDZIE[dzial], n)


def pliki(tajne):
    w = []
    for dzial, katalog in GDZIE.items():
        if dzial == 'tajne' and not tajne:
            continue
        nazwy = [n for n in (os.listdir(katalog) if os.path.isdir(katalog) else [])]
        if dzial == 'dane':
            for p in ('skany', 'podatnosci'):
                if os.path.isdir(os.path.join(katalog, p)):
                    nazwy += ['%s/%s' % (p, n) for n in os.listdir(os.path.join(katalog, p))]
        if dzial == 'tajne' and 'tmdb.key' not in nazwy:
            nazwy.append('tmdb.key')
        for n in sorted(nazwy):
            if WZORY[dzial].fullmatch(n):
                p = sciezka(dzial + '/' + n)
                if os.path.isfile(p) and not os.path.islink(p):
                    w.append((dzial + '/' + n, p))
    return w


def tresc(p):
    """Bazy SQLite przez mechanizm kopii, zeby zapis w trakcie nie zepsul kopii."""
    with open(p, 'rb') as f:
        b = f.read()
    if not p.endswith(('.db', '.sqlite3')) or not b.startswith(SQLITE):
        return b
    with tempfile.TemporaryDirectory() as t:
        cel = os.path.join(t, 'k')
        a, c = sqlite3.connect(p, timeout=20), sqlite3.connect(cel)
        try:
            a.backup(c)
        finally:
            a.close()
            c.close()
        with open(cel, 'rb') as f:
            return f.read()


def wersja(folder=TU):
    try:
        with open(os.path.join(folder, 'panel.html'), encoding='utf-8') as f:
            m = re.search(r"const panelReleases=\[\s*\['([\d.]{1,20})'", f.read())
        return m[1] if m else ''
    except (OSError, ValueError):
        return ''


def zrob(tajne, harmonogram=None):
    z = {n: tresc(p) for n, p in pliki(tajne)}
    opis = {'format': 1, 'panel': wersja(), 'kiedy': int(time.time()), 'tajne': bool(tajne), 'harmonogram': harmonogram,
            'pliki': {n: hashlib.sha256(b).hexdigest() for n, b in z.items()}}
    o = io.BytesIO()
    with tarfile.open(fileobj=o, mode='w:gz') as t:
        for n, b in [('opis.json', json.dumps(opis, ensure_ascii=False).encode()), *z.items()]:
            i = tarfile.TarInfo(n)
            i.size, i.mtime, i.mode = len(b), opis['kiedy'], 0o600
            t.addfile(i, io.BytesIO(b))
    return o.getvalue()


# ---------- szyfrowanie ----------
def klucz(haslo, sol):
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    return Scrypt(salt=sol, length=32, n=2 ** 16, r=8, p=1).derive(haslo.encode())


def szyfruj(b, haslo):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if len(haslo) < MIN_HASLO:
        raise Zla('Hasło do pliku musi mieć co najmniej %d znaków.' % MIN_HASLO)
    sol, nr = os.urandom(16), os.urandom(12)
    return MAGIA + sol + nr + AESGCM(klucz(haslo, sol)).encrypt(nr, b, MAGIA)


def odszyfruj(b, haslo):
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not haslo:
        raise Zla('Ta kopia jest zaszyfrowana. Wpisz hasło do pliku.')
    n = len(MAGIA)
    try:
        return AESGCM(klucz(haslo, b[n:n + 16])).decrypt(b[n + 16:n + 28], b[n + 28:], MAGIA)
    except (InvalidTag, ValueError):
        raise Zla('Złe hasło do pliku albo plik jest uszkodzony.')


# ---------- sprawdzanie ----------
def sprawdz_baze(n, b):
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, 'k')
        with open(p, 'wb') as f:
            f.write(b)
        c = sqlite3.connect(p)
        try:
            if c.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
                raise Zla('Baza %s w kopii jest uszkodzona.' % n)
        except sqlite3.Error:
            raise Zla('Baza %s w kopii jest uszkodzona.' % n)
        finally:
            c.close()


def sprawdz_plik(n, b):
    if n.endswith('.json'):
        try:
            d = json.loads(b)
        except ValueError:
            raise Zla('Plik %s w kopii jest uszkodzony.' % n)
        try:
            with open(sciezka(n), encoding='utf-8') as f:
                typ = type(json.load(f))
        except (OSError, ValueError):
            typ = type(d)
        if type(d) is not typ:
            raise Zla('Plik %s w kopii ma inny układ niż w tym panelu.' % n)
        if n == 'panel/tagi.json' and not (isinstance(d, dict) and all(
                isinstance(t, dict) and isinstance(t.get('cel'), str) and t['cel'] and all(c and c[0] not in '.@#' for c in t['cel'].split('/')) for t in d.values())):
            raise Zla('Lista tagów w kopii jest nieprawidłowa.')
    elif n.endswith(('.db', '.sqlite3')):
        if b and not b.startswith(SQLITE):
            raise Zla('Baza %s w kopii jest uszkodzona.' % n)
        sprawdz_baze(n, b)


def otworz(b, haslo=''):
    """Zwraca (opis, {nazwa: tresc}) dopiero po sprawdzeniu wszystkiego."""
    if b.startswith(MAGIA):
        b = odszyfruj(b, haslo)
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(b)) as g:
            surowe = g.read(MAKS_RAZEM + 1)
        if len(surowe) > MAKS_RAZEM:
            raise Zla('Kopia po rozpakowaniu jest za duża.')
        z = {}
        with tarfile.open(fileobj=io.BytesIO(surowe), mode='r:') as t:
            for i in t:
                if not i.isfile() or i.name in z or len(z) > MAKS_WPISOW:
                    raise Zla('To nie jest kopia zrobiona w tym panelu.')
                z[i.name] = t.extractfile(i).read()
        opis = json.loads(z.pop('opis.json'))
        if opis['format'] != 1 or set(opis['pliki']) != set(z):
            raise Zla('To nie jest kopia zrobiona w tym panelu.')
        opis['kiedy'] = int(opis['kiedy'])
    except Zla:
        raise
    except Exception as e:  # uszkodzone archiwum potrafi zglosic niemal kazdy blad
        print('kopia: %r' % e, file=sys.stderr, flush=True)
        raise Zla('To nie jest kopia zrobiona w tym panelu albo plik jest uszkodzony.')
    for n, x in z.items():
        sciezka(n)
        if hashlib.sha256(x).hexdigest() != opis['pliki'][n]:
            raise Zla('Plik %s w kopii jest uszkodzony.' % n)
        sprawdz_plik(n, x)
    return opis, z


# ---------- kopie na Raspberry Pi ----------
def zapisz(p, b, prawa):
    os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
    tmp = p + '.przywracany'
    with os.fdopen(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, prawa), 'wb') as f:
        f.write(b)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, prawa)
    os.replace(tmp, p)


def stan_pliku():
    try:
        with open(STAN, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def zapisz_stan(d):
    zapisz(STAN, json.dumps(d, ensure_ascii=False).encode(), 0o600)


def lista():
    try:
        l = sorted((n[:-7] for n in os.listdir(KOPIE) if re.fullmatch(r'\d{8}-\d{6}\.tar\.gz', n)), reverse=True)
    except OSError:
        return []
    return [{'id': i, 'rozmiar': os.path.getsize(os.path.join(KOPIE, i + '.tar.gz'))} for i in l]


def plik_kopii(i):
    if i not in [k['id'] for k in lista()]:
        raise Zla('Nie ma już tej kopii. Odśwież stronę.')
    return os.path.join(KOPIE, i + '.tar.gz')


def czytaj_kopie(i):
    with open(plik_kopii(i), 'rb') as f:
        return f.read()


def zachowaj(harmonogram=None):
    with blok:
        while True:
            i = time.strftime('%Y%m%d-%H%M%S')
            if not os.path.exists(os.path.join(KOPIE, i + '.tar.gz')):
                break
            time.sleep(.3)
        zapisz(os.path.join(KOPIE, i + '.tar.gz'), zrob(True, harmonogram), 0o600)
        chron = stan_pliku().get('kopia')
        for k in lista()[ILE_KOPII:]:
            if k['id'] != chron:
                os.remove(os.path.join(KOPIE, k['id'] + '.tar.gz'))
        return i


def usun(i):
    s = stan_pliku()
    if s.get('stan') in ('czeka', 'proba') and s.get('kopia') == i:
        raise Zla('Ta kopia zabezpiecza trwające przywracanie. Spróbuj za kilka minut.')
    os.remove(plik_kopii(i))


# ---------- przywracanie ----------
def przygotuj(z, harmonogram=None):
    """Zapisuje obecny stan i odklada nowe pliki. Podmiana nastapi przy starcie panelu."""
    with blok:
        if stan_pliku().get('stan') in ('czeka', 'proba'):
            raise Zla('Poprzednie przywracanie jeszcze trwa.')
        if shutil.disk_usage(DANE).free < 200_000_000 + 3 * sum(map(len, z.values())):
            raise Zla('Za mało wolnego miejsca na karcie systemowej.')
        shutil.rmtree(NOWE, ignore_errors=True)
        for n, b in z.items():
            sciezka(n)
            zapisz(os.path.join(NOWE, n), b, 0o600)
        i = zachowaj(harmonogram)
        zapisz_stan({'stan': 'czeka', 'kopia': i, 'pliki': sorted(z), 'proba': 0, 'kiedy': int(time.time())})
        return i


def podmien(z):
    for n, b in z.items():
        p = sciezka(n)
        tajny = n.startswith('tajne/')
        if p.endswith(('.db', '.sqlite3')):
            for k in ('-journal', '-wal', '-shm'):
                if os.path.exists(p + k):
                    os.remove(p + k)
        zapisz(p, b, 0o600 if tajny else (os.stat(p).st_mode & 0o777 if os.path.exists(p) else 0o644))


def cofnij_teraz(i):
    """Dla aktualizuj.py, gdy panel jest zatrzymany."""
    podmien(otworz(czytaj_kopie(i))[1])


def cofnij(s, powod):
    try:
        _, z = otworz(czytaj_kopie(s['kopia']))
        podmien(z)
        for n in s.get('dodane', []):
            if n not in z and os.path.exists(sciezka(n)):
                os.remove(sciezka(n))
        s.update(stan='cofnieto', tekst=powod + ' Wróciły ustawienia sprzed przywracania.')
    except Exception as e:
        print('kopia, cofanie: %r' % e, file=sys.stderr, flush=True)
        s.update(stan='blad', tekst=powod + ' Cofnięcie też się nie udało. Stan sprzed przywracania jest w pliku kopie/%s.tar.gz.' % s.get('kopia'))
    zapisz_stan(s)


def zastosuj():
    """Wolane na samym poczatku startu panelu. Nigdy nie zatrzymuje startu."""
    try:
        s = stan_pliku()
        if s.get('stan') == 'czeka':
            z = {}
            for n in s['pliki']:
                with open(os.path.join(NOWE, n), 'rb') as f:
                    z[n] = f.read()
            s.update(stan='proba', proba=1, dodane=[n for n in z if not os.path.exists(sciezka(n))])
            zapisz_stan(s)
            try:
                podmien(z)
            except Exception as e:
                print('kopia, podmiana: %r' % e, file=sys.stderr, flush=True)
                cofnij(s, 'Nie udało się podmienić plików.')
        elif s.get('stan') == 'proba':
            s['proba'] = s.get('proba', 1) + 1
            if s['proba'] > 3:
                cofnij(s, 'Panel nie działał poprawnie z przywróconymi ustawieniami.')
            else:
                zapisz_stan(s)
    except Exception as e:
        print('kopia: %r' % e, file=sys.stderr, flush=True)


def potwierdz(po=60):
    """Panel dziala od minuty, wiec przywrocone ustawienia zostaja."""
    time.sleep(po)
    with blok:
        s = stan_pliku()
        if s.get('stan') == 'proba':
            s.update(stan='ok', tekst='Przywrócono ustawienia.')
            zapisz_stan(s)
        if s.get('stan') != 'czeka':
            shutil.rmtree(NOWE, ignore_errors=True)


def info():
    s = stan_pliku()
    l = pliki(True)
    return {'kopie': lista(), 'min_haslo': MIN_HASLO, 'rozmiar': sum(os.path.getsize(p) for _, p in l), 'plikow': len(l),
            'przywracanie': {k: s.get(k) for k in ('stan', 'tekst', 'kiedy', 'kopia')} if s else None}
