"""Kino: platformy, ktore ktos oplaca, i filmy z Internet Archive."""
import json, os, re, threading, time, urllib.parse, urllib.request
import biblioteka, nazwij
from bakaj.core.bledy import Blad
from bakaj.core.polaczenia import BezPrzekierowan
from bakaj.core.sciezki import TAJNE
from bakaj.storage import jsony

KONFIG = os.path.join(TAJNE, 'kino-zrodla.json')
ARCHIWUM = 'https://archive.org/advancedsearch.php'
blok = threading.RLock()
platformy_tmdb = {'t': 0, 'l': []}
z_archiwum = {}                 # numery filmow -> (kiedy, wynik)
ZNANE = ['Netflix', 'HBO Max', 'Disney Plus', 'Amazon Prime Video', 'SkyShowtime', 'CANAL+', 'Player', 'Polsat Box Go', 'Apple TV', 'TVP', 'CDA Premium', 'Pilot WP', 'MUBI', 'Crunchyroll', 'FILMBOX+ Stream', 'Arte']


siec = urllib.request.build_opener(BezPrzekierowan)


def konfig():
    try:
        k = jsony.wczytaj(KONFIG, {})
    except ValueError:
        k = {}
    return {'platformy': k.get('platformy', []), 'archiwum': k.get('archiwum') is True}


def zapisz(k, plik=None):
    plik = plik or KONFIG
    jsony.zapisz_tajne(plik, k)


# ---------- Internet Archive ----------
def archiwum(filmy):
    """Filmy z kolekcji pelnometrazowych z podana wolna licencja. Zgadza sie musi caly tytul i rok."""
    znane, w = {}, {}
    for f in filmy:
        for t in {f['tytul'], f['oryginal']} - {''}:
            for r in (-1, 0, 1):
                znane[biblioteka.norma(t, int(f['data'][:4]) + r)] = f['id']
    tytuly = sorted({re.sub(r'["\\]', ' ', t) for f in filmy for t in (f['oryginal'] or f['tytul'],)})
    for i in range(0, len(tytuly), 25):
        q = 'mediatype:movies AND collection:feature_films AND licenseurl:*creativecommons.org* AND title:(%s)' % ' OR '.join('"%s"' % t for t in tytuly[i:i + 25])
        try:
            with urllib.request.urlopen(ARCHIWUM + '?' + urllib.parse.urlencode({'q': q, 'fl[]': ['identifier', 'title', 'year'], 'rows': 200, 'output': 'json'}, doseq=True), timeout=12) as o:
                l = json.loads(o.read(5_000_000))['response']['docs']
        except (OSError, ValueError, KeyError, TypeError):
            raise Blad('serwer nie odpowiada')
        for x in l:
            k = biblioteka.norma(str(x.get('title', '')), x.get('year'))
            if k in znane and re.fullmatch(r'[\w.-]+', x['identifier']):
                w.setdefault(znane[k], 'https://archive.org/details/' + x['identifier'])
    return w


def znajdz(filmy):
    """({id filmu: [{'nazwa', 'url'}]}, [opisy bledow])"""
    k, w, bledy = konfig(), {}, []
    if k['archiwum'] and filmy:
        klucz = frozenset(f['id'] for f in filmy)
        try:
            if not 0 <= time.time() - z_archiwum.get(klucz, (0,))[0] < 86400:
                z_archiwum[klucz] = time.time(), archiwum(filmy)
            for i, url in z_archiwum[klucz][1].items():
                w.setdefault(i, []).append({'nazwa': 'Internet Archive', 'url': url})
        except Blad as e:
            bledy.append('Internet Archive: %s' % e)
    return w, bledy


# ---------- strona ----------
def platformy():
    with blok:
        if platformy_tmdb['l'] and time.time() - platformy_tmdb['t'] < 86400:
            return platformy_tmdb['l']
    l = nazwij.api('/watch/providers/movie', watch_region='PL', language='pl-PL')['results']
    l = [x['provider_name'] for x in sorted(l, key=lambda x: (x.get('display_priorities') or {}).get('PL', 999))]
    l = [n for n in ZNANE if n in l] + l  # najpierw te, ktore sa popularne w Polsce
    l = list(dict.fromkeys(n for n in l if not re.search(r'Amazon Channel|Apple TV Channel|with Ads', n, re.I)))
    with blok:
        platformy_tmdb.update(t=time.time(), l=l)
    return l


def stan(d=None):
    k = konfig()
    try:
        l = platformy()
    except nazwij.Niepewne:
        l = []
    return {'platformy': k['platformy'], 'wszystkie': l + [p for p in k['platformy'] if p not in l], 'archiwum': k['archiwum']}


def ustaw(d):
    p = d.get('platformy')
    if not isinstance(p, list) or len(p) > 200 or not all(isinstance(x, str) and 0 < len(x) <= 100 for x in p):
        raise Blad('Nieprawidłowe dane.')
    with blok:
        k = konfig()
        k.update(platformy=list(dict.fromkeys(p)), archiwum=d.get('archiwum') is True)
        zapisz(k)
    return 'Zapisano.'


POST = {'/api/kino-zrodla': stan, '/api/kino-platformy': ustaw}
