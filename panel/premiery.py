"""Premiery: filmy i seriale z najblizszego miesiaca razem z miejscem, gdzie bedzie mozna je obejrzec. Dane z TMDB.

Miejsce filmu wynika z polskich dat premier (kino, internet, telewizja), a platforma z dopisku przy dacie, strony filmu
albo oferty w Polsce. Miejsce serialu to jego stacja lub platforma. Seriale bez znanego miejsca w Polsce sa pomijane."""
import concurrent.futures, datetime, os, re, sys, threading, time
import kino, nazwij
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'premiery.json')
WERSJA = 1
CO_ILE = 6 * 3600           # tak czesto lista jest pobierana od nowa
DNI = 31
STRON = {'movie': 5, 'tv': 10}      # po 20 pozycji na kazde zapytanie
NIE_SERIALE = {10763, 10767}        # wiadomosci i talk-show
# nazwa albo adres -> platforma dzialajaca w Polsce
PLATFORMY = [(re.compile(w, re.I), n) for w, n in (
    (r'netflix', 'Netflix'), (r'^hbo\b|^max$|\bhbo ?max\b|(^|[./])(hbo)?max\.com', 'HBO Max'),
    (r'prime ?video|^amazon( prime)?$|^prime$', 'Prime Video'), (r'^disney ?(\+|plus)$|disneyplus\.com', 'Disney+'),
    (r'^apple ?tv( ?(\+|plus))?$|(^|[./])tv\.apple\.com', 'Apple TV+'), (r'skyshowtime', 'SkyShowtime'),
    (r'^canal ?(\+|plus)( polska| premium| online)?$|canalplus\.com/pl', 'CANAL+'), (r'^player(\.pl)?$|(^|[./])player\.pl', 'Player'),
    (r'crunchyroll', 'Crunchyroll'), (r'^mubi$|(^|[./])mubi\.com', 'MUBI'), (r'polsat box go', 'Polsat Box Go'), (r'^tvp vod$|vod\.tvp\.pl', 'TVP VOD'))]
blok = threading.Lock()
pobieranie = {'movie': threading.Lock(), 'tv': threading.Lock()}


def platforma(s):
    return next((n for w, n in PLATFORMY if w.search((s or '').strip())), '')


def adres(u):
    m = re.match(r'https?://(?:www\.)?([^?#]+)', u or '')
    return platforma(m[1]) if m else ''


def bez_powtorek(l):
    return list(dict.fromkeys(x for x in l if x))


def oferta(x):
    """Abonamenty i darmowe serwisy w Polsce, bez wypozyczalni."""
    p = ((x.get('watch/providers') or {}).get('results') or {}).get('PL', {})
    l = sorted((d.get('display_priority', 99), d['provider_name']) for r in ('flatrate', 'free', 'ads') for d in p.get(r, []))
    return bez_powtorek(platforma(n) or n for _, n in l if not kino.POWTORKI.search(n))


def zwiastun(x):
    l = [v for v in (x.get('videos') or {}).get('results', []) if v['site'] == 'YouTube' and v['type'] in ('Trailer', 'Teaser') and re.fullmatch(r'[\w-]{11}', v['key'])]
    l.sort(key=lambda v: (v['iso_639_1'] != 'pl', v['type'] != 'Trailer', not v.get('official')))
    return l[0]['key'] if l else ''


# ---------- filmy ----------
def film(x, od, do):
    """Wydarzenia [data, rodzaj, [platformy]] w zakresie dat; rodzaj: kino, vod albo tv."""
    daty = [(k['iso_3166_1'], d['type'], d['release_date'][:10], d.get('note') or '') for k in x['release_dates']['results'] for d in k['release_dates']]
    pl = sorted((d, t, n) for k, t, d, n in daty if k == 'PL')
    strona, w = adres(x.get('homepage')), []
    if strona == 'Apple TV+' and not any('apple' in p['name'].lower() for p in x.get('production_companies', [])):
        strona = ''         # zwykla wypozyczalnia Apple, a nie film platformy
    if (x.get('release_date') or od) < str(int(od[:4]) - 2) + od[4:]:
        return []           # stary film dodany do platformy to nie premiera
    kina = [(d, t) for d, t, _ in pl if t in (2, 3)]
    # film grany juz wczesniej to wznowienie, a nie premiera; pokazy przedpremierowe (typ 2) nie przeszkadzaja
    nowe = [d for d, _ in kina if od <= d <= do]
    if nowe and not any(t == 3 and d < od for d, t in kina) and not any(d < str(int(od[:4]) - 1) + od[4:] for d, _ in kina):
        w.append([nowe[0], 'kino', []])
    for typ, rodzaj in ((4, 'vod'), (6, 'tv')):
        l = [(d, n) for d, t, n in pl if t == typ]
        if l and od <= l[0][0] <= do:
            w.append([l[0][0], rodzaj, bez_powtorek([platforma(l[0][1])]) or (bez_powtorek([strona]) or oferta(x) if typ == 4 else [])])
    # platformy wydaja swoje filmy tego samego dnia na calym swiecie, czesto bez osobnej polskiej daty
    if not pl:
        obce = sorted((d, k != 'US', platforma(n) or strona) for k, t, d, n in daty if t in (4, 6))
        if obce and od <= obce[0][0] <= do and obce[0][2]:
            w.append([obce[0][0], 'vod', [obce[0][2]]])
        elif not obce and strona and od <= (x.get('release_date') or '') <= do:
            w.append([x['release_date'], 'vod', [strona]])
    return sorted(w)


# ---------- seriale ----------
def serial(x, od, do):
    """(data, numer sezonu, [miejsca]) albo None, gdy w tym czasie nie zaczyna sie zaden sezon."""
    s = sorted((s['air_date'], s['season_number']) for s in x.get('seasons', []) if s.get('season_number', 0) > 0 and od <= (s.get('air_date') or '') <= do)
    n = x.get('next_episode_to_air') or {}
    if not s and n.get('episode_number') == 1 and n.get('season_number', 0) > 0 and od <= (n.get('air_date') or '') <= do:
        s = [(n['air_date'], n['season_number'])]
    if not s and od <= (x.get('first_air_date') or '') <= do:
        s = [(x['first_air_date'], 1)]
    if not s:
        return None
    # polska stacja telewizyjna zostaje pod wlasna nazwa
    stacje = [platforma(i['name']) or (i['name'] if i.get('origin_country') == 'PL' else '') for i in x.get('networks', [])]
    return s[0][0], s[0][1], bez_powtorek(stacje + [adres(x.get('homepage'))]) or oferta(x)


def pobierz(typ, dzis):
    od, do = str(dzis), str(dzis + datetime.timedelta(DNI))
    wspolne = dict(language='pl-PL', include_adult='false', sort_by='popularity.desc')
    if typ == 'movie':
        pytania = [dict(region=k, with_release_type=t, **{'release_date.gte': od, 'release_date.lte': do}) for k, t in (('PL', '2|3'), ('PL', '4|6'), ('US', '4|6'))]
        pytania.append({'primary_release_date.gte': od, 'primary_release_date.lte': do})
    else:
        pytania = [{'first_air_date.gte': od, 'first_air_date.lte': do}, {'air_date.gte': od, 'air_date.lte': do}]
    with concurrent.futures.ThreadPoolExecutor(8) as pool:
        def strona(q, n):
            return nazwij.api('/discover/' + typ, page=n, **wspolne, **q)
        pierwsze = list(pool.map(lambda q: strona(q, 1), pytania))
        reszta = [(q, n) for q, p in zip(pytania, pierwsze) for n in range(2, min(p['total_pages'], STRON[typ]) + 1)]
        rows = {x['id']: x for d in pierwsze + list(pool.map(lambda a: strona(*a), reszta)) for x in d['results']}
        rows = {i: x for i, x in rows.items() if not x.get('adult') and not NIE_SERIALE & set(x.get('genre_ids', []))}

        def szczegoly(i):
            try:
                return nazwij.api('/%s/%d' % (typ, i), language='pl-PL', include_video_language='pl,en',
                                  append_to_response='videos,watch/providers' + (',release_dates' if typ == 'movie' else ''))
            except nazwij.Niepewne:
                return None
        wyniki, braki, bez = [], 0, 0
        for i, x in zip(rows, pool.map(szczegoly, rows)):
            if not x:
                braki += 1
                continue
            if typ == 'movie':
                w = film(x, od, do)
                if not w:
                    continue
                dodatek = {'premiera': w[0][0], 'gdzie_premiera': w}
            else:
                w = serial(x, od, do)
                if not w:
                    continue
                if not w[2]:
                    bez += 1
                    continue
                dodatek = {'premiera': w[0], 'sezon': w[1], 'gdzie_premiera': [[w[0], 'serial', w[2]]]}
            pole = 'title' if typ == 'movie' else 'name'
            wiersz = {k: rows[i].get(k) for k in ('id', 'title', 'name', 'original_title', 'original_name', 'release_date', 'first_air_date',
                                                  'overview', 'poster_path', 'vote_average', 'vote_count', 'popularity')}
            if not kino.lacinka(wiersz[pole] or ''):
                wiersz[pole] = kino.english_title(-i if typ == 'tv' else i) or wiersz[pole]
            wyniki.append([wiersz, dict(dodatek, gatunki=[g['name'] for g in x.get('genres', [])], zwiastun=zwiastun(x))])
    if braki * 5 > len(rows):
        raise nazwij.Niepewne('TMDB nie podalo szczegolow')
    wyniki.sort(key=lambda w: (w[1]['premiera'], -(w[0]['popularity'] or 0)))
    return {'wersja': WERSJA, 'czas': time.time(), 'wyniki': wyniki, 'bez_miejsca': bez}


def zapisane(typ):
    w = jsony.wczytaj(PLIK, {}).get(typ)
    return w if w and w.get('wersja') == WERSJA else None


def odswiez(typ, wiek=CO_ILE):
    """Pobiera liste, jesli zapisana jest starsza niz wiek. Dwa zadania naraz nie pytaja TMDB podwojnie."""
    with pobieranie[typ]:
        w = zapisane(typ)
        if w and 0 <= time.time() - w['czas'] < wiek:
            return w
        w = pobierz(typ, datetime.date.today())
        with blok:
            d = jsony.wczytaj(PLIK, {})
            d[typ] = w
            os.makedirs(DANE, mode=0o700, exist_ok=True)
            jsony.zapisz(PLIK, d)
        return w


def lista(d):
    typ = d.get('type', 'movie')
    if typ not in ('movie', 'tv'):
        raise Blad('Wybierz filmy lub seriale.')
    w = zapisane(typ)
    if not w or time.time() - w['czas'] > 2 * 86400:
        try:
            w = odswiez(typ)
        except nazwij.Niepewne:
            if not w:
                kino.bezpiecznie(odswiez, typ)
                w = zapisane(typ)
    dzis = datetime.date.today()
    od, do = str(dzis), str(dzis + datetime.timedelta(DNI))
    wiersze = [x for x in w['wyniki'] if od <= x[1]['premiera'] <= do]
    k = kino.katalog({'results': [x[0] for x in wiersze], 'total_pages': 1, 'total_results': len(wiersze)}, typ, 1)
    dodatki = {(-x[0]['id'] if typ == 'tv' else x[0]['id']): x[1] for x in wiersze}
    for f in k['results']:
        x = dodatki[f['id']]
        f.update(x)
        with kino.blok:
            if str(f['id']) in kino.trafienia:
                kino.trafienia[str(f['id'])]['gatunki'] = x['gatunki']
    k.update(od=od, do=do, czas=w['czas'])
    return k


def petla():
    while True:
        time.sleep(45)
        for typ in ('movie', 'tv'):
            try:
                odswiez(typ)
            except nazwij.Niepewne:
                pass        # brak internetu, nastepna proba za kwadrans
            except Exception as e:
                print('premiery: %r' % e, file=sys.stderr, flush=True)
        time.sleep(855)


GET = {}
POST = {'/api/tv-premiery': lista}
