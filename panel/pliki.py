"""Menedzer plikow: przegladanie dyskow i tworzenie folderow. Nie otwiera, nie zmienia i nie usuwa plikow."""
import glob, os, re, stat, time
import codziennie, dyski, narzedzia
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

TU = os.path.dirname(os.path.abspath(__file__))
TORRENTY = os.path.join(os.path.dirname(TU), 'torrenty')
BIBLIOTEKI = os.path.join(os.path.dirname(TU), 'jellyfin', 'config', 'root', 'default', '*', '*.mblink')
NIE_DYSK = ('/proc', '/sys', '/dev', '/run')
LIMIT = 3000


def w_srodku(p, katalog):
    return p == katalog or p.startswith(katalog.rstrip('/') + '/')


def miejsca():
    d = [{'sciezka': x['gdzie'], 'nazwa': x['nazwa'], 'opis': 'System' if x['gdzie'] == '/' else 'Rozruch' if x['gdzie'].startswith('/boot') else
          'Filmy' if x['gdzie'] == codziennie.DYSK else x['model'] or 'Dysk', 'wolne': x.get('wolne'), 'razem': x['razem']}
         for x in narzedzia.dyski() if x['gdzie']]
    d.sort(key=lambda x: (x['sciezka'] == '/' or x['sciezka'].startswith('/boot'), x['sciezka']))
    if os.path.isdir(TORRENTY):
        d.append({'sciezka': os.path.realpath(TORRENTY), 'nazwa': 'torrenty', 'opis': 'Hotfoldery', 'wolne': None, 'razem': None})
    return d


def podlaczone():
    """Wszystkie dyski widziane teraz przez system, takze te bez folderu (sciezka pusta). Do listy wyboru dysku."""
    proste, wynik = {x['nazwa']: x for x in narzedzia.dyski()}, []
    for d in dyski.lista():
        cz = [{'opis': 'System' if c['punkt'] == '/' else 'Rozruch' if c['punkt'].startswith('/boot') else '', 'nazwa': c['etykieta'] or c['urzadzenie'], 'fs': c['fs'],
               'rozmiar': c['rozmiar'], 'uzyte': c['uzyte'], 'sciezka': c['punkt'], 'start': c['start'], 'szyfr': c['szyfr']}
              for c in d['czesci'] if not c['wolne'] and (c['fs'] or c['szyfr']) and c['fs'] != 'swap' and (c['punkt'] or not c['rozruch'])]
        x = proste.get(os.path.basename(d['sciezka']))
        if not cz and d['szyfr']:  # caly dysk zaszyfrowany, bez partycji
            cz = [{'opis': '', 'nazwa': d['model'], 'fs': d['fs'], 'rozmiar': d['rozmiar'], 'uzyte': None, 'sciezka': d['punkt'], 'start': 0, 'szyfr': d['szyfr']}]
        if not cz and x:  # pendrive bez tabeli partycji
            cz = [{'opis': '', 'nazwa': x['nazwa'], 'fs': x['system'], 'rozmiar': x['razem'], 'uzyte': x.get('uzyte'), 'sciezka': x['gdzie'] or ''}]
        wynik.append({'model': d['model'], 'rodzaj': d['rodzaj'], 'rozmiar': d['rozmiar'], 'dysk': {k: d[k] for k in ('sciezka', 'serial', 'rozmiar')}, 'czesci': cz})
    return wynik


def sciezka(s):
    p = str(s or '')
    if not p.startswith('/') or '\0' in p or len(p.encode('utf-8', 'surrogateescape')) > 4000:
        raise Blad('Nieprawidłowa ścieżka.')
    p = os.path.realpath(p)
    if any(w_srodku(p, x) for x in NIE_DYSK):
        raise Blad('To folder techniczny systemu, nie ma w nim plików z dysku.')
    return p


def mozna_tworzyc(p, dyski=None):
    """Tylko dyski z danymi i folder hotfolderow, nigdy system."""
    p = os.path.realpath(p)
    if p == os.path.realpath(TORRENTY):
        return True
    dyski = [x['sciezka'] for x in (dyski or miejsca()) if x['nazwa'] != 'torrenty']
    dysk = max((x for x in dyski if w_srodku(p, x)), key=len, default='/')
    if dysk == '/' or dysk.startswith('/boot') or not os.path.isdir(p) or not os.access(p, os.W_OK | os.X_OK):
        return False
    cz = os.path.relpath(p, dysk).split(os.sep)
    return not any(c[0] in '@#' or (c[0] == '.' and c != '.') for c in cz) and cz[0].lower() not in ('pobrane', 'lost+found')


def lista(d):
    m = miejsca()
    if not d.get('sciezka'):
        p = m[0]['sciezka'] if m else '/'
    else:
        p = sciezka(d['sciezka'])
    try:
        wpisy, za_duzo = [], False
        with os.scandir(p) as it:
            for e in it:
                if len(wpisy) >= LIMIT:
                    za_duzo = True
                    break
                try:
                    s, folder = e.stat(follow_symlinks=False), e.is_dir()
                    wpisy.append({'n': e.name, 'd': folder, 'r': None if folder else s.st_size, 'c': int(s.st_mtime), 'l': stat.S_ISLNK(s.st_mode)})
                except OSError:
                    wpisy.append({'n': e.name, 'd': False, 'r': None, 'c': None, 'l': False})
    except PermissionError:
        raise Blad('Brak uprawnień do folderu %s.' % p)
    except NotADirectoryError:
        raise Blad('To jest plik, nie folder.')
    except OSError:
        raise Blad('Nie ma już folderu %s.' % p)
    wpisy.sort(key=lambda w: (not w['d'], w['n'].lower()))
    dysk = os.path.realpath(codziennie.DYSK)
    return {'sciezka': p, 'wyzej': None if p == '/' else os.path.dirname(p), 'wpisy': wpisy, 'za_duzo': za_duzo, 'miejsca': m,
            'mozna': mozna_tworzyc(p, m), 'biblioteka': os.path.relpath(p, dysk) if w_srodku(p, dysk) and codziennie.dysk_jest() else codziennie.wzgledna(p) if codziennie.numer(codziennie.wzgledna(p)) else None,
            'tagi': {codziennie.pelna(t['cel']): n for n, t in jsony.wczytaj(codziennie.TAGI).items()}}


def rozmiar(d):
    p, koniec = sciezka(d.get('sciezka')), time.time() + 8
    bajty = pliki = foldery = 0
    for g, kat, pl in os.walk(p):
        kat[:] = [k for k in kat if not any(w_srodku(os.path.join(g, k), x) for x in NIE_DYSK)]
        foldery += len(kat)
        for n in pl:
            try:
                bajty += os.lstat(os.path.join(g, n)).st_size
                pliki += 1
            except OSError:
                pass
        if time.time() > koniec:
            break
    return {'bajty': bajty, 'pliki': pliki, 'foldery': foldery, 'niepelny': time.time() > koniec}


def w_jellyfin(p):
    """Czy folder nalezy juz do biblioteki Jellyfin. None, gdy nie da sie sprawdzic."""
    widziane = codziennie.do_jellyfina(p)
    biblioteki = []
    for f in glob.glob(BIBLIOTEKI):
        try:
            with open(f, encoding='utf-8') as g:
                biblioteki.append(g.read().strip())
        except OSError:
            pass
    return any(w_srodku(widziane, b) for b in biblioteki) if biblioteki else None


def utworz(d):
    n, rodzaj = str(d.get('nazwa') or '').strip(), d.get('rodzaj')
    if (not n or n[0] in '.@#' or n[-1] == '.' or len(n.encode('utf-8', 'surrogateescape')) > 200
            or re.search(r'[<>:"/\\|?*\x00-\x1f]', n) or not n.isprintable()):
        raise Blad('Nieprawidłowa nazwa folderu. Nie może zaczynać się od kropki, @ ani # i zawierać znaków < > : " / \\ | ? *.')
    if rodzaj == 'hotfolder':
        if not re.fullmatch(r'\w(?:[\w .-]{0,38}[\w-])?', n):
            raise Blad('Nazwa hotfolderu musi pasować do nazwy tagu: do 40 znaków, litery, cyfry, spacje, - i _.')
        rodzic = TORRENTY
    elif rodzaj == 'film':
        if not codziennie.dysk_jest():
            raise Blad('Dysk z filmami nie jest podłączony.')
        rodzic = os.path.join(codziennie.DYSK, str(d.get('gdzie') or '').strip('/'))
    else:
        rodzic = d.get('sciezka')
    p = sciezka(rodzic)
    if rodzaj == 'film' and not w_srodku(p, os.path.realpath(codziennie.DYSK)):
        raise Blad('Wybierz folder na dysku z filmami.')
    if not mozna_tworzyc(p):
        raise Blad('Tutaj nie można tworzyć folderów. Wybierz dysk z filmami.')
    if p == os.path.realpath(codziennie.DYSK) and n.lower() in ('pobrane', 'lost+found'):
        raise Blad('Nazwa „%s” jest zajęta przez pobieranie.' % n)
    if any(x.lower() == n.lower() for x in os.listdir(p)):  # Windows nie rozroznia wielkosci liter
        raise Blad('W tym miejscu jest już „%s”.' % n)
    nowy = os.path.join(p, n)
    try:
        os.mkdir(nowy)
    except OSError as e:
        raise Blad('Nie udało się utworzyć folderu: %s.' % e.strerror)
    ok = 'Utworzono folder „%s”.' % n
    if rodzaj == 'film' and w_jellyfin(nowy) is False:
        ok += ' Żeby filmy z niego było widać w Jellyfin, dodaj tam bibliotekę z folderem /media%s.' % nowy[len(os.path.realpath(codziennie.DYSK)):]
    return {'tekst': ok, 'sciezka': nowy}


def wolne_hotfoldery():
    """Hotfoldery, ktore nie maja jeszcze tagu."""
    try:
        t = jsony.wczytaj(codziennie.TAGI)
        return sorted(e.name for e in os.scandir(TORRENTY) if e.is_dir(follow_symlinks=False) and e.name[0] not in '.@#'
                      and not t.get(e.name, {}).get('hotfolder'))
    except OSError:
        return []
