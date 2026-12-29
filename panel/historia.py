"""Historia pobran (baza SQLite), sprawdzanie kopii w bibliotece i ostrzeganie, ze film juz jest."""
import contextlib, glob, os, re, sqlite3, sys, threading, time
import codziennie, nazwij
from bakaj.core.sciezki import BIBLIOTEKA, DANE, JELLYFIN_BAZA, PLAKATY
from bakaj.core.wideo import FILM
from bakaj.storage import bazy as sqlite, jsony

TU = os.path.dirname(os.path.abspath(__file__))
KLOG = os.path.join(TU, 'kopiuj.log')
BAZA = os.path.join(DANE, 'historia.db')
blok = threading.RLock()
kopie = {}      # nazwa -> (kiedy sprawdzono, wynik)
pamiec = {'t': 0, 'd': None}
WPIS = re.compile(r'(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (SKOPIOWANO|POMINIETO, juz istnieje): ([^/]+)/(.+?)(?: \(z: (.+)\))?$')


def baza():
    return sqlite.polaczenie(BAZA, blok)


def start():
    os.makedirs(DANE, mode=0o700, exist_ok=True)
    with baza() as b:
        b.execute('CREATE TABLE IF NOT EXISTS pobrania (id INTEGER PRIMARY KEY, nazwa TEXT NOT NULL, tag TEXT NOT NULL, hash TEXT DEFAULT \'\', torrent TEXT DEFAULT \'\','
                  ' folder TEXT DEFAULT \'\', sciezka TEXT DEFAULT \'\', ino INTEGER DEFAULT 0, plik TEXT DEFAULT \'\', film INTEGER DEFAULT 0, rozmiar INTEGER DEFAULT 0,'
                  ' kiedy INTEGER, wynik TEXT, tytul TEXT DEFAULT \'\', rok INTEGER, jid TEXT DEFAULT \'\', UNIQUE (nazwa, tag))')
        pierwszy = not b.execute('PRAGMA user_version').fetchone()[0]
    if pierwszy:  # to, co skopiowano, zanim powstala baza
        try:
            with open(KLOG, encoding='utf-8', errors='replace') as f:
                wpisy = [m for m in map(WPIS.match, f.read().splitlines()) if m]
        except FileNotFoundError:
            wpisy = []
        for m in wpisy:
            dopisz(m[5] or m[4], m[3], m[4], os.path.join(codziennie.DYSK, 'pobrane', m[5] or m[4]), 'skopiowano' if m[2] == 'SKOPIOWANO' else 'istnieje',
                   time.mktime(time.strptime(m[1], '%Y-%m-%d %H:%M:%S')))
        with baza() as b:
            b.execute('PRAGMA user_version = 1')


# ---------- pliki ----------
def pliki(p):
    """[(sciezka wzgledna, rozmiar)] plikow filmowych, a gdy ich nie ma, wszystkich."""
    if not os.path.isdir(p):
        return [(os.path.basename(p), os.path.getsize(p))]
    w = []
    for g, kat, nazwy in os.walk(p):
        kat[:] = [k for k in kat if k[0] not in '.@']
        w += [(os.path.relpath(os.path.join(g, n), p), os.path.getsize(os.path.join(g, n))) for n in nazwy if n[0] != '.']
    filmy = [x for x in w if FILM.search(x[0])]
    naj = max((r for _, r in filmy), default=0)
    return [x for x in filmy if x[1] >= naj / 10] or w


def zgodne(src, p):
    """Czy w kopii p sa wszystkie filmy z pobranego src, co do bajta wielkosci."""
    l = pliki(src)
    for rel, rozmiar in l:
        x = os.path.join(p, rel) if os.path.isdir(p) else p
        if not os.path.isfile(x) or os.path.getsize(x) != rozmiar:
            return False
    return bool(l)


def miejsce(w):
    """Gdzie teraz lezy kopia: tam, gdzie ja zapisano, albo pod nowa nazwa lub w innym folderze."""
    if not w['sciezka']:
        return None
    p = os.path.join(codziennie.DYSK, w['sciezka'])
    if os.path.lexists(p):
        return p
    try:
        foldery = {t['cel'] for t in jsony.wczytaj(codziennie.TAGI).values()} | {w['folder']}
        for f in sorted(foldery):
            d = os.path.join(codziennie.DYSK, f)
            for n in os.listdir(d) if os.path.isdir(d) else ():
                x = os.path.join(d, n)
                if n[0] in '.@#' or not w['film']:
                    continue
                # ten sam i-wezel to za malo: po skasowaniu moze go dostac inny film
                if os.lstat(x).st_ino == w['ino'] and w['film'] == max(r for _, r in pliki(x) or [('', 0)]):
                    return x
                y = os.path.join(x, w['plik'])
                if os.path.isfile(y) and os.path.getsize(y) == w['film']:
                    return x
    except (OSError, ValueError):
        pass
    return None


# ---------- zapis ----------
def dopisz(nazwa, tag, final, src, wynik, kiedy=None):
    """Wywoluje kopiowanie. Klopot z historia nie moze go przerwac."""
    try:
        cel = jsony.wczytaj(codziennie.TAGI, {}).get(tag, {}).get('cel', '')
        rel = os.path.join(cel, final) if cel and final else ''
        p = os.path.join(codziennie.DYSK, rel)
        l = pliki(src) if os.path.exists(src) else pliki(p) if rel and os.path.exists(p) else []
        plik, film = max(l, key=lambda x: x[1]) if l else ('', 0)
        ino = os.lstat(p).st_ino if rel and os.path.lexists(p) else 0
        with baza() as b:
            b.execute('DELETE FROM pobrania WHERE nazwa = ? AND tag = \'\'', (nazwa,))
            b.execute('INSERT INTO pobrania (nazwa, tag, folder, sciezka, ino, plik, film, rozmiar, kiedy, wynik) VALUES (?,?,?,?,?,?,?,?,?,?)'
                      ' ON CONFLICT (nazwa, tag) DO UPDATE SET folder = excluded.folder, sciezka = excluded.sciezka, ino = excluded.ino, plik = excluded.plik,'
                      ' film = excluded.film, rozmiar = excluded.rozmiar, kiedy = excluded.kiedy, wynik = excluded.wynik, hash = \'\', tytul = \'\', rok = NULL, jid = \'\'',
                      (nazwa, tag, cel, rel, ino, os.path.basename(plik), film, sum(r for _, r in l), int(kiedy or time.time()), wynik))
        kopie.pop(nazwa, None)
    except (OSError, ValueError, sqlite3.Error) as e:
        print('historia: %r' % e, file=sys.stderr, flush=True)


def uzupelnij(torrenty):
    """Lista z qBittorrenta: dopisuje identyfikator i pobrania, ktorych tag nic nie kopiuje. torrenty: (nazwa na dysku, slownik)."""
    with baza() as b:
        znane = {}
        for w in b.execute('SELECT nazwa, hash FROM pobrania'):
            znane.setdefault(w['nazwa'], w['hash'])
        for n, t in torrenty:
            if t.get('progress', 0) < 1:
                continue
            if n not in znane and 0 < t.get('completion_on', 0) < time.time() - 120:
                b.execute('INSERT OR IGNORE INTO pobrania (nazwa, tag, hash, torrent, rozmiar, kiedy, wynik) VALUES (?, \'\', ?, ?, ?, ?, \'bez\')',
                          (n, t['hash'], t['name'], t.get('size', 0), t['completion_on']))
            elif znane.get(n) == '':
                b.execute('UPDATE pobrania SET hash = ?, torrent = ? WHERE nazwa = ?', (t['hash'], t['name'], n))
    return set(znane)


def pobrane(nazwa):
    """Sciezka pobrania. Torrent z folderem i jednym plikiem ma nazwe pliku, ktory lezy w podfolderze. Niejednoznaczne: None."""
    d = os.path.join(codziennie.DYSK, 'pobrane')
    if os.path.lexists(os.path.join(d, nazwa)):
        return os.path.join(d, nazwa)
    l = [os.path.join(g, nazwa) for g, _, pl in os.walk(d) if nazwa in pl]
    return l[0] if len(l) == 1 else None


def bezpieczny(nazwa):
    """Czy pobrany torrent mozna usunac z plikami: kazda kopia, ktora mial dostac, jest w bibliotece i ma wszystkie filmy."""
    t = time.time()
    if nazwa in kopie and t - kopie[nazwa][0] < 30:
        return kopie[nazwa][1]
    ok = False
    try:
        if codziennie.dysk_jest():
            with baza() as b:
                w = [dict(x) for x in b.execute('SELECT * FROM pobrania WHERE nazwa = ?', (nazwa,))]
            src = pobrane(nazwa) if w else None
            ok = bool(src) and os.path.exists(src)
            for x in w if ok else ():
                p = miejsce(x)
                ok = ok and x['wynik'] in ('skopiowano', 'istnieje') and bool(p) and zgodne(src, p)
    except (OSError, sqlite3.Error) as e:
        print('historia: %r' % e, file=sys.stderr, flush=True)
        ok = False
    kopie[nazwa] = (t, ok)
    return ok


# ---------- Jellyfin ----------
def ident(x):
    return (x or '').replace('-', '').lower()


def bez_roku(tytul, rok):
    return (tytul or '').removesuffix(' (%s)' % rok)


def jellyfin():
    """Filmy i seriale ze wszystkich folderow Jellyfin: {id: opis}; opis serialu ma odcinki."""
    with blok:
        if pamiec['d'] is not None and 0 <= time.time() - pamiec['t'] < 60:
            return pamiec['d']
        w = {}
        try:
            b = sqlite.do_odczytu(JELLYFIN_BAZA)
            try:
                obrazy = dict(b.execute('SELECT ItemId, Path FROM BaseItemImageInfos WHERE ImageType = 0').fetchall())
                wiersze = b.execute("SELECT Id, Type, Name, OriginalTitle, ProductionYear, Path, SeriesId, ParentIndexNumber, IndexNumber FROM BaseItems WHERE Path LIKE '/media/%'"
                                    " AND (Type LIKE '%.Movies.Movie' OR Type LIKE '%.TV.Series' OR Type LIKE '%.TV.Episode')").fetchall()
            finally:
                b.close()
            for r in wiersze:
                if not r['Type'].endswith('.Episode'):
                    w[ident(r['Id'])] = {'id': ident(r['Id']), 'serial': r['Type'].endswith('.Series'), 'tytul': bez_roku(r['Name'], r['ProductionYear']), 'oryginal': r['OriginalTitle'] or '',
                                         'rok': r['ProductionYear'], 'sciezki': [codziennie.DYSK + r['Path'][len('/media'):]], 'plakat': obrazy.get(r['Id']), 'odcinki': set()}
            for r in wiersze:
                s = w.get(ident(r['SeriesId'])) if r['Type'].endswith('.Episode') else None
                if s:
                    s['odcinki'].add((r['ParentIndexNumber'], r['IndexNumber']))
                    s['sciezki'].append(codziennie.DYSK + r['Path'][len('/media'):])
        except sqlite3.Error as e:
            print('historia: %r' % e, file=sys.stderr, flush=True)
        pamiec.update(t=time.time(), d=w)
        return w


def z_plakatem(i):
    """Opis dla biblioteka.plakat: seriale i filmy, ktorych nie ma na liscie biblioteki."""
    f = jellyfin().get(i)
    return f if f and f['plakat'] else None


def stary_plakat(i):
    """Zmniejszony wczesniej plakat filmu, ktorego Jellyfin juz nie ma."""
    l = sorted(glob.glob(os.path.join(PLAKATY, i + '-*.jpg'))) if re.fullmatch('[0-9a-f]{32}', i) else []
    if l:
        with open(l[-1], 'rb') as f:
            return f.read()


# ---------- rozpoznawanie ----------
def ten_sam(a, b):
    return bool(a['tytuly'] & b['tytuly']) and (not a['rok'] or not b['rok'] or abs(a['rok'] - b['rok']) <= 1) and a['sezon'] == b['sezon'] and (
        a['odcinek'] is None or b['odcinek'] is None or a['odcinek'] == b['odcinek'])


def gola(n):
    return re.sub(r'[\W_]', '', re.sub(nazwij.WIDEO, '', n, flags=re.I)).lower()


def w_bibliotece(x):
    """Kopie filmu lub serialu x we wszystkich folderach Jellyfin i folderach tagow."""
    wynik, byly = [], set()

    def dodaj(tytul, rok, p, **k):
        if p not in byly and os.path.exists(p):
            byly.add(p)
            wynik.append(dict(k, zrodlo='biblioteka', tytul='%s (%d)' % (tytul, rok) if rok else tytul, gdzie=os.path.relpath(os.path.dirname(p), codziennie.DYSK)))

    opis = {}  # pozycja na dysku -> jakosc i rozmiar z ostatniego skanu biblioteki
    for f in jsony.wczytaj(BIBLIOTEKA, {}).get('filmy', []):
        opis[os.path.join(codziennie.DYSK, f['folder'], f['nazwa'])] = f
    korzenie = {os.path.join(codziennie.DYSK, t['cel']) for t in jsony.wczytaj(codziennie.TAGI).values()}
    for j in jellyfin().values():
        o = {'tytuly': {nazwij.norm(j['tytul']), nazwij.norm(j['oryginal'])} - {''}, 'rok': j['rok'], 'sezon': None, 'odcinek': None}
        if j['serial']:
            if not ten_sam(dict(x, sezon=None, odcinek=None), o):
                continue
            odc = [e for s, e in j['odcinki'] if x['sezon'] is None or s == x['sezon']]
            if x['odcinek'] is not None:
                odc = [e for e in odc if e == x['odcinek']]
            if odc:
                dodaj(j['tytul'], j['rok'], j['sciezki'][0], serial=True, sezon=x['sezon'], odcinek=x['odcinek'], odcinki=len(odc))
        elif x['sezon'] is None and ten_sam(x, o):
            p = j['sciezki'][0]
            while os.path.dirname(p) not in korzenie and len(p) > len(codziennie.DYSK) + 1:
                p = os.path.dirname(p)
            p = p if os.path.dirname(p) in korzenie else j['sciezki'][0]
            f = opis.get(p, {})
            dodaj(j['tytul'], j['rok'], p, jakosc=f.get('jakosc', ''), rozmiar=f.get('rozmiar'))
    for d in sorted(korzenie):
        for n, p in codziennie.pozycje(d) if os.path.isdir(d) else ():
            f = opis.get(p, {})
            o = nazwij.rozpoznaj(n)
            if f and o['sezon'] is None:
                o['tytuly'] = o['tytuly'] | {nazwij.norm(bez_roku(f['tytul'], f['rok'])), nazwij.norm(f['oryginal'])} - {''}
            if ten_sam(x, o):
                dodaj(bez_roku(f.get('tytul'), f.get('rok')) or o['tytul'], f.get('rok') or o['rok'], p, jakosc=f.get('jakosc', ''), rozmiar=f.get('rozmiar'))
    return wynik


def szukaj(nazwa, skroty=(), obecne=()):
    """Gdzie juz jest to, co opisuje torrent: na liscie torrentow, w historii i w bibliotece."""
    x = nazwij.rozpoznaj(nazwa)
    wynik = [{'zrodlo': 'lista', 'tytul': n} for n in obecne if gola(n) == gola(nazwa) or ten_sam(x, nazwij.rozpoznaj(n))]
    bib = w_bibliotece(x) if codziennie.dysk_jest() else []
    if not bib and x['rok'] and x['sezon'] is None:  # tytul angielski, a na dysku polski
        with contextlib.suppress(nazwij.Niepewne):
            p = nazwij.nowa_nazwa(nazwa)
            x['tytuly'] = x['tytuly'] | {nazwij.norm(p.rsplit(' (', 1)[0])}
            bib = w_bibliotece(x) if codziennie.dysk_jest() else []
    with baza() as b:
        for w in b.execute('SELECT * FROM pobrania ORDER BY kiedy DESC').fetchall():
            n = w['torrent'] or w['nazwa']
            o = nazwij.rozpoznaj(n)
            if w['tytul'] and o['sezon'] is None:
                o['tytuly'] = o['tytuly'] | {nazwij.norm(w['tytul'])}
            if w['hash'] and w['hash'][:40] in skroty or gola(nazwa) in (gola(n), gola(w['nazwa'])) or ten_sam(x, o):
                wynik.append({'zrodlo': 'historia', 'tytul': n, 'kiedy': w['kiedy'], 'rozmiar': w['rozmiar']})
    return (bib + wynik)[:8]


# ---------- strona ----------
def opisane(w):
    """Uzupelnia tytul i plakat, gdy Jellyfin juz zna film."""
    w = dict(w)
    p = miejsce(w)
    w['jest'] = bool(p)
    if p and not w['jid']:
        for j in jellyfin().values():
            if any(s == p or s.startswith(p + '/') for s in j['sciezki']):
                w.update(tytul=j['tytul'], rok=j['rok'], jid=j['id'])
                with baza() as b:
                    b.execute('UPDATE pobrania SET tytul = ?, rok = ?, jid = ? WHERE id = ?', (w['tytul'], w['rok'], w['jid'], w['id']))
                break
    if not w['tytul']:
        m = re.fullmatch(r'(.+) \(((?:19|20)\d\d)\)', os.path.basename(w['sciezka']))
        o = {'tytul': m[1], 'rok': int(m[2])} if m else nazwij.rozpoznaj(w['torrent'] or w['nazwa'])
        w.update(tytul=o['tytul'], rok=o['rok'])
    s = nazwij.rozpoznaj(w['torrent'] or w['nazwa'])
    return {'tytul': w['tytul'], 'rok': w['rok'], 'sezon': s['sezon'], 'odcinek': s['odcinek'], 'id': w['jid'] or None, 'torrent': w['torrent'] or w['nazwa'],
            'folder': w['folder'], 'rozmiar': w['rozmiar'], 'kiedy': w['kiedy'], 'wynik': w['wynik'], 'jest': w['jest']}


def lista():
    with baza() as b:
        w = b.execute('SELECT * FROM pobrania ORDER BY kiedy DESC, id DESC LIMIT 30').fetchall()
        ile = b.execute('SELECT count(*) FROM pobrania').fetchone()[0]
    return {'pobrania': [opisane(x) for x in w], 'ile': ile, 'dysk': codziennie.dysk_jest()}


GET = {'/api/historia': lista}
POST = {}
