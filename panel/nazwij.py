#!/usr/bin/env python3
"""Polski tytul i rok filmu z TMDB na podstawie nazwy pobranego folderu.

nazwij.py nazwa "Film.1999.1080p"   -> wypisuje "Polski tytul (1999)" albo nic
nazwij.py lista FOLDER...           -> tylko lista propozycji, niczego nie zmienia
Gdy dopasowanie nie jest pewne, nazwa zostaje bez zmian (powod na stderr).
"""
import datetime, json, os, re, sys, unicodedata, urllib.parse, urllib.request
from bakaj.core.bledy import Niepewne
from bakaj.core.wideo import WIDEO

API = os.environ.get('TMDB_API', 'https://api.themoviedb.org/3')
KEY = os.environ.get('TMDB_KEY_FILE', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tmdb.key'))
SEZON = re.compile(r'(?<![a-z0-9])(?:s(\d{1,2})(?:[ ._-]?e(\d{1,3}))?(?!\d)|(?:sezon|season)[ ._-]?(\d{1,2})(?!\d))', re.I)
JAKOSC = re.compile(
    r'\b(2160p|1080[pi]|720p|576p|480p|4k|uhd|multi|pldub|dubpl|lektor|napisy|dubbing|blu-?ray|b[dr]rip|dvdrip|'
    r'web-?dl|web-?rip|webrip|hdtv|remux|x26[45]|h ?26[45]|xvid|hevc|10bit)\b', re.I)


def norm(s):
    s = unicodedata.normalize('NFKD', re.sub(r'\band\b|&', ' ', s.casefold()).replace('ł', 'l'))
    return ''.join(c for c in s if c.isalnum())


def rozbierz(nazwa):
    """Zwraca (kandydaci na tytul, rok)."""
    s = re.sub(WIDEO, '', nazwa, flags=re.I)
    s = ''.join(c for c in s if unicodedata.category(c) != 'Cf')
    if ' ' not in s:
        s = re.sub(r'[._]', ' ', s)
    if re.search(r'\b(19|20)\d\d\s*-\s*(19|20)\d\d\b', s):
        raise Niepewne('kolekcja kilku filmow')
    m = JAKOSC.search(s)
    if m and m.start() > 0:
        s = s[:m.start()]
    max_rok = datetime.date.today().year + 1
    lata = [x for x in re.finditer(r'(?<!\d)(19|20)\d\d(?!\d)', s) if x.start() > 0 and int(x[0]) <= max_rok]
    if not lata:
        raise Niepewne('brak roku w nazwie')
    rok = int(lata[-1][0])
    t = s[:lata[-1].start()].rstrip(' ([-.')
    t = re.sub(r'\[[^\]]*\]', ' ', t)
    czesci = [t] + re.split(r'\s{2,}|\s+-\s+', t)
    kand = []
    for c in czesci:
        c = re.sub(r'\s+', ' ', c.replace('.', ' ')).strip(' -')
        if norm(c) and c not in kand:
            kand.append(c)
    if not kand:
        raise Niepewne('brak tytulu w nazwie')
    return kand, rok


def rozpoznaj(nazwa):
    """{'tytuly': znormalizowane tytuly, 'tytul', 'rok', 'sezon', 'odcinek'} z nazwy torrenta albo folderu."""
    m = SEZON.search(nazwa)
    if m and m.start() > 0:
        t = re.sub(r'\[[^\]]*\]', ' ', re.sub(r'[._]', ' ', nazwa[:m.start()]))
        t = re.sub(r'\s+', ' ', re.sub(r'(?<!\d)\(?(19|20)\d\d\)?\s*$', '', t.strip(' -(')) or t).strip(' -(')
        if norm(t):
            return {'tytuly': {norm(t)}, 'tytul': t, 'rok': None, 'sezon': int(m[1] or m[3]), 'odcinek': int(m[2]) if m[2] else None}
    try:
        kand, rok = rozbierz(nazwa)
        return {'tytuly': {norm(k) for k in kand}, 'tytul': kand[0], 'rok': rok, 'sezon': None, 'odcinek': None}
    except Niepewne:
        pass
    t = re.sub(r'\[[^\]]*\]', ' ', re.sub(r'[._]', ' ', re.sub(WIDEO, '', nazwa, flags=re.I)))
    j = JAKOSC.search(t)
    t = re.sub(r'\s+', ' ', t[:j.start()] if j and j.start() > 0 else t).strip(' -([')
    return {'tytuly': {norm(t)} - {''}, 'tytul': t or nazwa, 'rok': None, 'sezon': None, 'odcinek': None}


def api(sciezka, **p):
    if 'api_key' not in p:  # podany jest tylko przy sprawdzaniu nowego klucza
        try:
            with open(KEY) as f:
                p['api_key'] = f.read().strip()
        except OSError:
            raise Niepewne('brak klucza TMDB')
    try:
        with urllib.request.urlopen(API + sciezka + '?' + urllib.parse.urlencode(p), timeout=10) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise Niepewne('TMDB odpowiedzial kodem %d' % e.code)
    except Exception as e:  # bez tresci bledu: adres zawiera klucz
        raise Niepewne('brak polaczenia z TMDB (%s)' % type(e).__name__)


def szukaj(tytul, rok):
    filmy = {}
    for jezyk in ('pl-PL', 'en-US'):
        for w in api('/search/movie', query=tytul, year=rok, language=jezyk).get('results', []):
            f = filmy.setdefault(w['id'], {'tytuly': set(), 'pl': None})
            f['tytuly'] |= {norm(w.get('title') or ''), norm(w.get('original_title') or '')}
            f['rok'] = int((w.get('release_date') or '0')[:4] or 0)
            f['glosy'] = w.get('vote_count') or 0
            if jezyk == 'pl-PL':
                f['pl'] = w.get('title')
    filmy = {i: f for i, f in filmy.items() if abs(f['rok'] - rok) <= 1 and f['pl']}
    szukany = norm(tytul)
    traf = [f for f in filmy.values() if szukany in f['tytuly']]
    if not traf:
        for i, f in list(filmy.items())[:5]:
            alt = api('/movie/%d/alternative_titles' % i).get('titles', [])
            if szukany in {norm(a.get('title') or '') for a in alt}:
                traf.append(f)
    dokladne = [f for f in traf if f['rok'] == rok]
    traf = sorted(dokladne or traf, key=lambda f: -f['glosy'])
    if len(traf) > 1 and not (traf[0]['glosy'] >= 20 and traf[0]['glosy'] >= 10 * traf[1]['glosy']):
        raise Niepewne('kilka filmow o tym tytule i roku')
    return traf[0] if traf else None


def czysta(s):
    s = re.sub(r'\s*:\s*', ' - ', s)
    s = re.sub(r'[/\\|]', '-', s)
    s = re.sub(r'[<>"?*\x00-\x1f]', '', s)
    return re.sub(r'\s+', ' ', s).strip(' .')


def propozycje(tytul, rok=None):
    """Lista filmow do recznego wyboru, najpierw z podanego roku."""
    wynik = {}
    for p in ([{'year': rok}] if rok else []) + [{}]:
        for w in api('/search/movie', query=tytul, language='pl-PL', **p).get('results', []):
            t, r = czysta(w.get('title') or ''), (w.get('release_date') or '')[:4]
            if t and r:
                wynik.setdefault('%s (%s)' % (t, r), w.get('original_title') or '')
    return [{'nazwa': n, 'oryginal': o} for n, o in list(wynik.items())[:8]]


def nowa_nazwa(nazwa):
    kand, rok = rozbierz(nazwa)
    for k in kand:
        f = szukaj(k, rok)
        if f and czysta(f['pl']):
            return '%s (%d)' % (czysta(f['pl']), f['rok'])
    raise Niepewne('nie znaleziono pewnego dopasowania: %s, %d' % (kand[0], rok))


def main():
    if len(sys.argv) >= 3 and sys.argv[1] == 'nazwa':
        try:
            print(nowa_nazwa(sys.argv[2]))
        except Niepewne as e:
            print(e, file=sys.stderr)
            return 1
    elif len(sys.argv) >= 3 and sys.argv[1] == 'lista':
        for d in sys.argv[2:]:
            for n in sorted(os.listdir(d)):
                if n[0] in '.@#' or not os.path.isdir(os.path.join(d, n)):
                    continue
                try:
                    nowa, uwaga = nowa_nazwa(n), ''
                    if nowa == n:
                        nowa, uwaga = '', 'juz poprawna'
                    elif os.path.exists(os.path.join(d, nowa)):
                        nowa, uwaga = '', 'istnieje juz: ' + nowa
                except Niepewne as e:
                    nowa, uwaga = '', str(e)
                print('\t'.join((d, n, nowa, uwaga)))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
