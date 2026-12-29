"""Legalne bazy filmowe z API, wlaczane w Ustawieniach. Nowa baza to funkcja pobierajaca dane i wpis w BAZY."""
import concurrent.futures, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request
import nazwij, zrodla
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE, TAJNE
from bakaj.storage import jsony

KONFIG = os.path.join(TAJNE, 'kino-api.json')  # sa tu klucze
PAMIEC = os.path.join(DANE, 'kino-bazy.json')
PROBA = (238, 'tt0068646')      # Ojciec chrzestny: na nim sprawdzamy klucz
OMDB = 'https://www.omdbapi.com/'
WIKIDATA = 'https://query.wikidata.org/sparql'
MOTN = {'motn': ('https://api.movieofthenight.com/v4', 'X-API-Key'), 'rapidapi': ('https://streaming-availability.p.rapidapi.com', 'X-RapidAPI-Key')}
blok = threading.RLock()
bledy = {}                      # id bazy -> ostatni blad


def pytaj(url, parametry, naglowki=None):
    r = urllib.request.Request(url + '?' + urllib.parse.urlencode(parametry), headers=dict({'Accept': 'application/json', 'User-Agent': 'PanelMediow/1.0'}, **(naglowki or {})))
    try:
        with zrodla.siec.open(r, timeout=12) as o:  # bez przekierowan, zeby klucz nie trafil gdzie indziej
            d = json.loads(o.read(5_000_000))
        if not isinstance(d, dict):
            raise ValueError
        return d
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        tresc = e.read(2000).decode('utf-8', 'replace').lower()
        raise Blad('limit zapytań na dziś lub na ten miesiąc jest wyczerpany' if e.code == 429 or 'limit' in tresc or 'quota' in tresc else
                   'baza nie przyjmuje klucza' if e.code in (401, 403) else 'baza odpowiedziała kodem %d' % e.code)
    except (OSError, urllib.error.URLError):
        raise Blad('baza teraz nie odpowiada')
    except ValueError:
        raise Blad('baza odpowiedziała w nieznany sposób')


# ---------- bazy: (numer TMDB, numer IMDb, zapisane ustawienia) -> oceny, oferty, linki ----------
def omdb(tmdb, imdb, u):
    d = pytaj(OMDB, {'apikey': u['klucz'], 'i': imdb}) if imdb else {}
    if d.get('Response') == 'False' and 'not found' not in d.get('Error', '').lower():
        raise Blad('limit zapytań na dziś jest wyczerpany' if 'limit' in d['Error'].lower() else 'baza odrzuciła zapytanie')
    nazwy = {'Internet Movie Database': 'IMDb'}
    return {'oceny': [[nazwy.get(o['Source'], o['Source']), o['Value']] for o in d.get('Ratings', [])]}


def motn(tmdb, imdb, u):
    adres, naglowek = MOTN[u['wariant']]
    d = pytaj('%s/shows/%s' % (adres, imdb), {'country': 'pl'}, {naglowek: u['klucz']}) if imdb else {}
    typy = {'free': 'za darmo', 'subscription': 'abonament', 'addon': 'dodatkowy pakiet', 'rent': 'wypożyczenie', 'buy': 'zakup'}
    w = {}
    for o in (d.get('streamingOptions') or {}).get('pl', []):
        if o['type'] in typy and o['link'].startswith('https://'):
            cena = o.get('price') or {}
            x = {'serwis': o['service']['name'], 'typ': typy[o['type']], 'cena': cena.get('formatted', ''), 'jakosc': o.get('quality', '').upper(), 'url': o['link'], 'k': (list(typy).index(o['type']), float(cena.get('amount') or 0))}
            stara = w.get((x['serwis'], o['type']))
            if not stara or x['k'] < stara['k']:  # ta sama oferta bywa w kilku jakosciach, zostaje najtansza
                w[x['serwis'], o['type']] = x
    return {'oferty': [{k: v for k, v in x.items() if k != 'k'} for x in sorted(w.values(), key=lambda x: x['k'])]}


def wikidata(tmdb, imdb, u):
    # wd:Q89347362 = caly film w Wikimedia Commons, czyli na wolnej licencji lub z domeny publicznej
    q = 'SELECT ?fw ?film WHERE { ?i wdt:P4947 "%d". OPTIONAL { ?i wdt:P5032 ?fw } OPTIONAL { ?i p:P10 ?s. ?s ps:P10 ?film; pq:P3831 wd:Q89347362 } } LIMIT 5' % tmdb
    l, linki = pytaj(WIKIDATA, {'format': 'json', 'query': q}).get('results', {}).get('bindings', []), []
    fw = next((x['fw']['value'] for x in l if 'fw' in x), '')
    film = next((x['film']['value'] for x in l if 'film' in x), '')
    if re.fullmatch(r'\d+', fw, re.A):
        linki.append({'nazwa': 'Filmweb', 'url': 'https://www.filmweb.pl/film?Id=' + fw})
    if '/Special:FilePath/' in film:
        linki.append({'nazwa': 'Cały film w Wikimedia Commons', 'url': 'https://commons.wikimedia.org/wiki/File:' + film.split('/Special:FilePath/')[1]})
    return {'linki': linki}


BAZY = {
    'omdb': {'f': omdb, 'nazwa': 'OMDb', 'opis': 'Oceny z IMDb, Rotten Tomatoes i Metacritic w szczegółach filmu.', 'klucz': True,
             'skad': 'https://www.omdbapi.com/apikey.aspx', 'uwaga': 'Darmowy klucz przychodzi mailem i wystarcza na 1000 zapytań dziennie. Tylko do użytku prywatnego.', 'czas': 3 * 86400},
    'motn': {'f': motn, 'nazwa': 'Streaming Availability', 'opis': 'Ceny zakupu i wypożyczenia w Polsce oraz linki prosto do filmu na platformie.', 'klucz': True,
             'skad': 'https://www.movieofthenight.com/about/api', 'uwaga': 'Darmowy plan to 1000 zapytań miesięcznie. Panel pyta dopiero po otwarciu filmu i pamięta odpowiedź przez dobę.', 'czas': 86400,
             'warianty': [['motn', 'Movie of the Night'], ['rapidapi', 'RapidAPI']]},
    'wikidata': {'f': wikidata, 'nazwa': 'Wikidata', 'opis': 'Link do filmu w Filmwebie, a przy starych tytułach także cały film z Wikimedia Commons.', 'klucz': False,
                 'skad': 'https://www.wikidata.org/', 'uwaga': 'Otwarta baza Wikimedia. Nie potrzebuje klucza.', 'czas': 7 * 86400}}


def konfig():
    try:
        k = jsony.wczytaj(KONFIG, {})
    except ValueError:
        return {}
    return {i: u for i, u in k.items() if i in BAZY}


def pobierz(i, u, tmdb, imdb):
    try:
        return BAZY[i]['f'](tmdb, imdb, u)
    except (KeyError, TypeError, ValueError, AttributeError):
        raise Blad('baza odpowiedziała w nieznany sposób')


def oceny(ident, imdb):
    """[[serwis, ocena]] z OMDb, gdy ktos je wlaczyl. Ujemny ident to serial; pamiec jest wspolna z film()."""
    u, x, teraz = konfig().get('omdb'), 'omdb:%d' % ident, time.time()
    if not u or not re.fullmatch(r'tt\d{7,10}', imdb or '', re.A):
        return []
    with blok:
        w = jsony.wczytaj(PAMIEC, {}).get(x)
    if w and 0 <= teraz - w['t'] < BAZY['omdb']['czas']:
        return w['d']['oceny']
    d = pobierz('omdb', u, ident, imdb)
    with blok:
        os.makedirs(DANE, mode=0o700, exist_ok=True)
        jsony.zapisz(PAMIEC, {**jsony.wczytaj(PAMIEC, {}), x: {'t': int(teraz), 'd': d}})
    return d['oceny']


# ---------- strona ----------
def stan(d=None):
    try:
        nazwij.api('/configuration')
        tmdb = ''
    except nazwij.Niepewne as e:
        tmdb = 'Brakuje klucza TMDB.' if 'klucza' in str(e) else 'TMDB teraz nie odpowiada lub nie przyjmuje klucza.'
    k = konfig()
    return {'tmdb': tmdb, 'bazy': [dict({x: b[x] for x in ('nazwa', 'opis', 'klucz', 'skad', 'uwaga')}, id=i, warianty=b.get('warianty', []),
                                        wl=i in k, wariant=k.get(i, {}).get('wariant', ''), blad=bledy.get(i, '') if i in k else '') for i, b in BAZY.items()]}


def wlacz(d):
    i, klucz = d.get('id'), str(d.get('klucz') or '').strip()
    if not isinstance(i, str) or i not in BAZY:
        raise Blad('Nie ma takiej bazy.')
    u = {}
    if BAZY[i]['klucz']:
        if not re.fullmatch(r'[A-Za-z0-9_.-]{6,200}', klucz):
            raise Blad('Wpisz prawidłowy klucz.')
        u['klucz'] = klucz
    if 'warianty' in BAZY[i]:
        u['wariant'] = d.get('wariant')
        if u['wariant'] not in [w for w, _ in BAZY[i]['warianty']]:
            raise Blad('Wybierz, skąd masz klucz.')
    try:
        if not any(pobierz(i, u, *PROBA).values()):
            raise Blad('baza nie zwróciła danych dla filmu próbnego')
    except Blad as e:
        raise Blad('Nie włączono: %s.' % e)
    with blok:
        k = konfig()
        k[i] = u
        zrodla.zapisz(k, KONFIG)
        bledy.pop(i, None)
    return 'Połączenie działa. Włączono: %s.' % BAZY[i]['nazwa']


def wylacz(d):
    with blok:
        k = konfig()
        if not k.pop(str(d.get('id')), None) is not None:
            raise Blad('Ta baza jest już wyłączona.')
        zrodla.zapisz(k, KONFIG)
        bledy.pop(d['id'], None)
    return 'Wyłączono: %s.%s' % (BAZY[d['id']]['nazwa'], ' Klucz usunięto z panelu.' if BAZY[d['id']]['klucz'] else '')


def film(d):
    """Dane jednego filmu ze wszystkich wlaczonych baz. Awaria jednej nie przeszkadza pozostalym."""
    try:
        tmdb = int(d.get('id'))
    except (TypeError, ValueError):
        raise Blad('Nie ma takiego filmu.')
    k, teraz, w = konfig(), time.time(), {'oceny': [], 'oferty': [], 'linki': [], 'bledy': []}
    if not k:
        return w
    with blok:
        p = jsony.wczytaj(PAMIEC, {})
    mam = {i: p[x]['d'] for i in k for x in ['%s:%d' % (i, tmdb)] if x in p and 0 <= teraz - p[x]['t'] < BAZY[i]['czas']}
    brak = [i for i in k if i not in mam]
    imdb = ''
    if any(BAZY[i]['klucz'] for i in brak):
        try:
            imdb = nazwij.api('/movie/%d' % tmdb).get('imdb_id') or ''
        except nazwij.Niepewne:
            brak = [i for i in brak if not BAZY[i]['klucz']]
            w['bledy'].append('TMDB: baza teraz nie odpowiada')

    def sprawdz(i):
        try:
            return i, pobierz(i, k[i], tmdb, imdb if re.fullmatch(r'tt\d{7,10}', imdb, re.A) else ''), ''
        except Blad as e:
            return i, None, str(e)
    if brak:
        with concurrent.futures.ThreadPoolExecutor(len(brak)) as wat:
            wyniki = list(wat.map(sprawdz, brak))
        with blok:
            p = {x: v for x, v in jsony.wczytaj(PAMIEC, {}).items() if 0 <= teraz - v['t'] < 30 * 86400}
            for i, dane, blad in wyniki:
                bledy[i] = blad
                if dane is None:
                    w['bledy'].append('%s: %s' % (BAZY[i]['nazwa'], blad))
                else:
                    mam[i] = dane
                    if imdb or not BAZY[i]['klucz']:  # numer IMDb moze sie jeszcze pojawic
                        p['%s:%d' % (i, tmdb)] = {'t': int(teraz), 'd': dane}
            os.makedirs(DANE, mode=0o700, exist_ok=True)
            jsony.zapisz(PAMIEC, p)
    for dane in mam.values():
        for x, l in dane.items():
            w[x] += l
    return w


POST = {'/api/kino-bazy': stan, '/api/kino-bazy-wlacz': wlacz, '/api/kino-bazy-wylacz': wylacz, '/api/kino-bazy-film': film}
