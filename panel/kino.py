"""Zakladka Kino: filmy z polskich kin wedlug miesiaca premiery i powiadomienia, gdy mozna je obejrzec w domu. Dane i plakaty z TMDB."""
import calendar, concurrent.futures, contextlib, glob, hashlib, json, os, re, sys, threading, time, unicodedata, urllib.error, urllib.request
import alerty, bazy, biblioteka, nazwij, zrodla
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE, LISTY
from bakaj.storage import jsony

PLIK = os.path.join(DANE, 'kino.json')
OZNACZONE = os.path.join(DANE, 'kino-moje.json')
DOSTEP = os.path.join(DANE, 'kino-dostep.json')
CO_ILE = 12 * 3600              # co tyle sekund sprawdzamy kazdy obserwowany film
POWTORKI = re.compile(r'Amazon Channel|Apple TV Channel|with Ads', re.I)  # ta sama platforma pod druga nazwa
GLOWNE = ['US', 'GB', 'DE', 'FR']
KRAJE = {'US': 'USA', 'GB': 'Wielka Brytania', 'DE': 'Niemcy', 'FR': 'Francja', 'ES': 'Hiszpania', 'IT': 'Włochy', 'CZ': 'Czechy', 'CA': 'Kanada', 'JP': 'Japonia', 'KR': 'Korea Południowa', 'IN': 'Indie'}
PUSTE = {'abonament': [], 'darmowe': [], 'sklep': [], 'polska': None, 'zagranica': None, 'etap': 0, 'plan': None}
OBRAZY = 'https://image.tmdb.org/t/p/w342/'
OD_ROKU = 1990
STRON = 5                       # po 20 filmow
blok = threading.RLock()
gatunki = {}


def bezpiecznie(f, *a, **k):
    try:
        return f(*a, **k)
    except nazwij.Niepewne as e:
        t = str(e)
        raise Blad('Brakuje klucza TMDB, więc nie ma skąd pobrać filmów.' if 'klucza' in t else
                   'TMDB nie przyjmuje klucza.' if '401' in t else 'Baza filmów TMDB teraz nie odpowiada. Spróbuj za chwilę.')


def lacinka(s):
    return not any(c.isalpha() and 'LATIN' not in unicodedata.name(c, 'LATIN') for c in s)


def zakres(rok, m):
    return '%d-%02d-01' % (rok, m), '%d-%02d-%02d' % (rok, m, calendar.monthrange(rok, m)[1])


def poprzedni(rok, m):
    return (rok, m - 1) if m > 1 else (rok - 1, 12)


# ---------- pobieranie ----------
def data_w_polsce(ident, od, do):
    """Dzien wejscia do kin w tym miesiacu, gdy lista podaje inny, np. pokaz festiwalowy."""
    for k in nazwij.api('/movie/%d/release_dates' % ident)['results']:
        if k['iso_3166_1'] == 'PL':
            for d in sorted(x['release_date'][:10] for x in k['release_dates'] if x['type'] in (2, 3)):
                if od <= d <= do:
                    return d
    return ''


def pobierz(rok, m):
    od, do = zakres(rok, m)
    if not gatunki:
        gatunki.update({g['id']: g['name'] for g in nazwij.api('/genre/movie/list', language='pl-PL')['genres']})
    q = {'region': 'PL', 'with_release_type': '2|3', 'sort_by': 'popularity.desc', 'release_date.gte': od, 'release_date.lte': do}
    filmy, strona, stron = {}, 1, 1
    while strona <= min(stron, STRON):
        d = nazwij.api('/discover/movie', language='pl-PL', page=strona, **q)
        stron = d['total_pages']
        ang = {x['id']: x for x in nazwij.api('/discover/movie', language='en-US', page=strona, **q)['results']}
        for x in d['results']:
            a = ang.get(x['id'], {})
            data = x.get('release_date') or ''
            if not od <= data <= do:
                data = data_w_polsce(x['id'], od, do)
            if not data or x.get('adult'):
                continue
            tytul = x['title'] if lacinka(x['title']) else a.get('title') or x['title']
            filmy[x['id']] = {
                'id': x['id'], 'tytul': tytul, 'oryginal': x['original_title'] if x['original_title'] != tytul else '', 'data': data,
                'opis': x.get('overview') or a.get('overview') or '', 'po_angielsku': not x.get('overview') and bool(a.get('overview')),
                'gatunki': [gatunki[g] for g in x.get('genre_ids', []) if g in gatunki], 'popularnosc': x.get('popularity') or 0,
                'ocena': round(x['vote_average'], 1) if x.get('vote_count', 0) >= 10 else None, 'glosy': x.get('vote_count', 0),
                'plakat': (x.get('poster_path') or a.get('poster_path') or '').lstrip('/')}
        strona += 1
    return list(filmy.values())


def miesiac(rok, m):
    """(filmy, czas pobrania, czy to starszy zapis, bo TMDB nie odpowiada)"""
    teraz, klucz = time.time(), '%d-%02d' % (rok, m)
    with blok:
        w = jsony.wczytaj(PLIK, {}).get(klucz)
    # dawne miesiace juz sie prawie nie zmieniaja
    swiezy = 12 * 3600 if zakres(rok, m)[1] > time.strftime('%F', time.localtime(teraz - 60 * 86400)) else 30 * 86400
    if w and 0 <= teraz - w['czas'] < swiezy:
        return w['filmy'], w['czas'], False
    try:
        filmy = bezpiecznie(pobierz, rok, m)
    except Blad:
        if w:
            return w['filmy'], w['czas'], True
        raise
    with blok:
        d = jsony.wczytaj(PLIK, {})
        d[klucz] = {'czas': teraz, 'filmy': filmy}
        os.makedirs(DANE, mode=0o700, exist_ok=True)
        jsony.zapisz(PLIK, d)
    return filmy, teraz, False


# ---------- strona ----------
def moje():
    """Klucze filmow z biblioteki: numery TMDB oraz tytul z rokiem."""
    return {k for f in jsony.wczytaj(biblioteka.PLIK, {}).get('filmy', []) for k in f.get('klucze', [])}


def w_bibliotece(f, mam):
    if f['id'] < 0 or not f.get('data','')[:4].isdigit():
        return False
    r = int(f['data'][:4])
    return 't:%d' % f['id'] in mam or any(biblioteka.norma(f['tytul'], x) in mam for x in (r - 1, r))


def pokaz(d):
    teraz = time.localtime()
    try:
        rok, m = int(d.get('rok') or teraz.tm_year), int(d.get('miesiac') or teraz.tm_mon)
    except (TypeError, ValueError):
        raise Blad('Nieprawidłowy miesiąc.')
    if not (OD_ROKU <= rok <= teraz.tm_year + 2 and 1 <= m <= 12):
        raise Blad('Nieprawidłowy miesiąc.')
    filmy, czas, stare = miesiac(rok, m)
    znane, byly, mam = {f['id'] for f in filmy}, [], moje()
    if '%d-%02d' % (rok, m) <= time.strftime('%Y-%m', teraz):  # filmy graja zwykle kilka tygodni
        with contextlib.suppress(Blad):
            byly = [f for f in miesiac(*poprzedni(rok, m))[0] if f['id'] not in znane]

    o = oznaczone()

    with blok:
        saved = jsony.wczytaj(DOSTEP, {})
    def opis(f):
        entry = saved.get(str(f['id']), {})
        cached = entry.get('g') if 0 <= time.time()-entry.get('t',0) < CO_ILE else None
        return dict(f, platformy_start=cached, mam=w_bibliotece(f, mam), stan=o.get(str(f['id']), {}).get('stan', ''))
    return {'rok': rok, 'miesiac': m, 'dzis': time.strftime('%F', teraz), 'od_roku': OD_ROKU, 'do_roku': teraz.tm_year + 2, 'czas': czas, 'stare': stare, 'ile': ile(), 'platformy': zrodla.konfig()['platformy'],
            'filmy': [opis(f) for f in filmy], 'poprzednie': [opis(f) for f in byly]}


def film(d):
    try:
        ident = int(d.get('id'))
    except (TypeError, ValueError):
        raise Blad('Nie ma takiego filmu.')
    x = bezpiecznie(nazwij.api, '/movie/%d' % ident, language='pl-PL', append_to_response='credits,videos,release_dates,watch/providers', include_video_language='pl,en')
    zw = [v for v in x['videos']['results'] if v['site'] == 'YouTube' and v['type'] in ('Trailer', 'Teaser') and re.fullmatch(r'[\w-]{11}', v['key'])]
    zw.sort(key=lambda v: (v['iso_639_1'] != 'pl', v['type'] != 'Trailer', not v.get('official')))
    return {'minuty': x.get('runtime') or 0, 'rezyseria': [o['name'] for o in x['credits']['crew'] if o['job'] == 'Director'][:3],
            'obsada': [o['name'] for o in x['credits']['cast'][:6]], 'kraje': [k['iso_3166_1'] for k in x.get('production_countries', [])][:4],
            'zwiastun': zw[0]['key'] if zw else '', 'gdzie': dostep(x)}


# ---------- interesuje mnie / ignoruj ----------
def oznaczone():
    return jsony.wczytaj(OZNACZONE, {})


def zapisz_oznaczone(d):
    os.makedirs(DANE, mode=0o700, exist_ok=True)
    jsony.zapisz(OZNACZONE, d)


def nowe():
    """Liczba obserwowanych filmow z wiadomoscia, ktorej nikt jeszcze nie widzial."""
    try:
        with blok:
            return sum(bool(w.get('nowe')) for w in oznaczone().values())
    except ValueError:
        return 0


def dostep(x):
    """Gdzie film jest w dobrej jakosci. etap: 0 nigdzie, 1 za granica, 2 w Polsce do kupienia lub wypozyczenia, 3 w abonamencie."""
    p, dzis = x['watch/providers']['results'].get('PL', {}), time.strftime('%F')

    def nazwy(*rodzaje):
        w = sorted((d.get('display_priority', 99), d['provider_name']) for r in rodzaje for d in p.get(r, []))
        return list(dict.fromkeys(n for _, n in w if not POWTORKI.search(n)))
    daty = sorted((d['release_date'][:10], k['iso_3166_1'], 'plyta' if d['type'] == 5 else 'cyfrowo')
                  for k in x['release_dates']['results'] for d in k['release_dates'] if d['type'] in (4, 5))
    kina = sorted(d['release_date'][:10] for k in x['release_dates']['results'] if k['iso_3166_1'] == 'PL' for d in k['release_dates'] if d['type'] in (2, 3))
    pl, obce = [d for d in daty if d[1] == 'PL'], [d for d in daty if d[1] != 'PL']
    byly = sorted((d for d in obce if d[0] <= dzis), key=lambda d: (GLOWNE.index(d[1]) if d[1] in GLOWNE else 99, d[0]))
    g = {'abonament': nazwy('flatrate', 'free', 'ads'), 'darmowe': nazwy('free', 'ads'), 'sklep': nazwy('rent', 'buy'), 'polska': next((d for d in pl if d[0] <= dzis), None), 'zagranica': byly[0] if byly else None}
    g['premiera'] = kina[0] if kina else None  # w polskich kinach
    g['etap'] = 3 if g['abonament'] else 2 if g['sklep'] or g['polska'] else 1 if byly else 0
    przyszle = [d for d in pl if d[0] > dzis] or ([d for d in obce if d[0] > dzis] if not g['etap'] else [])
    g['plan'] = przyszle[0] if przyszle and g['etap'] < 2 else None
    return g


def sprawdz_dostep(ident):
    if ident < 0:
        data = nazwij.api('/tv/%d/watch/providers' % -ident)
        return dostep({'watch/providers':data, 'release_dates':{'results':[]}})
    return dostep(nazwij.api('/movie/%d' % ident, language='pl-PL', append_to_response='release_dates,watch/providers'))


def wiadomosc(f, g, platformy):
    if g['etap'] == 3:
        t = 'jest już w abonamencie: ' + ', '.join(platformy or g['abonament'])
    elif g['sklep']:
        t = 'można już obejrzeć w domu, do kupienia lub wypożyczenia: ' + ', '.join(g['sklep'])
    else:
        d, k, r = g['polska'] or g['zagranica']
        t = 'wyszedł %s%s (od %s.%s.%s)' % ('na płycie' if r == 'plyta' else 'w wersji cyfrowej',
                                            ' w Polsce' if k == 'PL' else ' za granicą, kraj: ' + KRAJE.get(k, k), d[8:], d[5:7], d[:4])
    return ('Serial' if f['id'] < 0 else 'Film') + ' „%s” %s' % (f['tytul'], t)


def zapisz_dostep(ident, g):
    """Zapisuje wynik sprawdzenia i powiadamia o tym, co nowe. Pierwszy wynik jest tylko punktem wyjscia."""
    with blok:
        d = oznaczone()
        w = d.get(str(ident))
        if not w or w['stan'] != 'chce':
            return None
        pierwszy, znane = w.get('etap') is None, w.get('platformy', [])
        doszly = [n for n in g['abonament'] if n not in znane]
        t = None if pierwszy or not (g['etap'] > w['etap'] or doszly) else wiadomosc(w['film'], g, doszly)
        # raz zgloszony etap zostaje, zeby chwilowy brak w TMDB nie dal drugiego powiadomienia
        w.update(gdzie=g, sprawdzono=int(time.time()), etap=max(g['etap'], w.get('etap') or 0), platformy=znane + doszly)
        if t and w_bibliotece(w['film'], moje()):
            t = None
        if t:
            w.update(nowe=True, wiesci=(w.get('wiesci', []) + [{'t': int(time.time()), 'tekst': t}])[-10:])
        zapisz_oznaczone(d)
    if t:
        with alerty.blok:
            alerty.otworz('kino:%s' % ident, 'kino', t, None, '')
            alerty.zamknij('kino:%s' % ident)
    return t


def obchod(co=CO_ILE):
    """Sprawdza filmy, ktorych dawno nie sprawdzano. Zwraca (ile sprawdzono, ile nowosci)."""
    with blok:
        l = [(w.get('sprawdzono', 0), k) for k, w in oznaczone().items() if w['stan'] == 'chce' and not 0 <= time.time() - w.get('sprawdzono', 0) < co]
    ile = wiesci = 0
    for _, k in sorted(l):
        try:
            g = sprawdz_dostep(int(k))
        except nazwij.Niepewne as e:
            if '404' not in str(e):
                raise
            g = dict((oznaczone().get(k) or {}).get('gdzie') or PUSTE)  # filmu nie ma juz w TMDB
        wiesci += bool(zapisz_dostep(int(k), g))
        ile += 1
    return ile, wiesci


def petla():
    while True:
        time.sleep(60)
        try:
            with kino_ex.db() as c:
                hours=kino_ex.prefs(c)['stream']
            if hours:
                obchod(hours*3600)
        except nazwij.Niepewne:
            pass  # brak internetu, nastepna proba za 10 minut
        except Exception as e:
            print('kino: %r' % e, file=sys.stderr, flush=True)
        time.sleep(540)


# Ujemne identyfikatory oznaczają seriale. Dodatnie zachowują format zapisanych filmów.
trafienia = {}

def szukaj(d):
    q = str(d.get('q') or '').strip()
    rodzaj = d.get('type', 'multi')
    page = d.get('page',1)
    if not 1 <= len(q) <= 150 or rodzaj not in ('movie','tv','multi') or type(page) is not int or not 1 <= page <= 500:
        raise Blad('Sprawdź tytuł, rodzaj i numer strony.')
    data = porcja('/search/'+rodzaj, page, d.get('size', 20), query=q, language='pl-PL', include_adult='false')
    return katalog(data, rodzaj, page)


def porcja(sciezka, page, size, **params):
    """Strona z size wynikami zlozona ze stron TMDB, ktore maja zawsze po 20 pozycji."""
    if type(size) is not int or size not in (20, 25, 50, 100):
        raise Blad('Wybierz 25, 50 albo 100 wyników na stronie.')
    od = (page-1)*size
    if od >= 10000:  # TMDB nie oddaje stron powyzej 500
        raise Blad('Nie ma już dalszych wyników.')
    pierwsza = od//20+1
    data = bezpiecznie(nazwij.api, sciezka, page=pierwsza, **params)
    ostatnia = min((od+size-1)//20+1, data.get('total_pages') or 0, 500)
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        reszta = list(pool.map(lambda n: bezpiecznie(nazwij.api, sciezka, page=n, **params), range(pierwsza+1, ostatnia+1)))
    rows = [x for d in [data]+reszta for x in d.get('results', [])][od-(pierwsza-1)*20:][:size]
    rows = list({(x.get('media_type'), x.get('id')): x for x in rows}.values())
    return dict(data, results=rows, total_pages=-(-min(data.get('total_results') or 0, 10000)//size))


def katalog(data, rodzaj, page):
    mam = moje()
    results = []
    with blok:
        saved = oznaczone()
        for x in data.get('results',[]):
            typ = x.get('media_type',rodzaj)
            if typ not in ('movie','tv') or x.get('adult') or not x.get('id'):
                continue
            tv = typ=='tv'
            ident = -x['id'] if tv else x['id']
            name = x.get('name' if tv else 'title')
            orig = x.get('original_name' if tv else 'original_title') or ''
            if not (name or orig):
                continue
            row = dict(id=ident,typ=typ,tytul=name or orig,oryginal=orig if orig!=name else '',
                       data=x.get('first_air_date' if tv else 'release_date') or '',
                       opis=x.get('overview') or '',plakat=(x.get('poster_path') or '').lstrip('/'),
                       gatunki=[],ocena=x.get('vote_average') or 0,glosy=x.get('vote_count') or 0,
                       popularnosc=x.get('popularity') or 0,po_angielsku=False)
            key = str(ident)
            trafienia.pop(key,None)
            trafienia[key]=row
            results.append(dict(row,stan=saved.get(key,{}).get('stan',''),mam=w_bibliotece(row,mam)))
        while len(trafienia)>1000:
            trafienia.pop(next(iter(trafienia)))
    return dict(results=results,page=page,pages=min(500,data.get('total_pages') or 0),
                total=data.get('total_results',0), platformy=zrodla.konfig()['platformy'])

vod_cache = {}
vod_oferty = {}


def vod_opcje(d):
    typ=d.get('type','movie')
    if typ not in ('movie','tv'):
        raise Blad('Wybierz filmy lub seriale.')
    with blok:
        stamp, opts=vod_cache.get(typ,(0,None))
    if not opts or time.time()-stamp>86400:
        params=dict(language='pl-PL')
        rows=bezpiecznie(nazwij.api,'/watch/providers/'+typ,watch_region='PL',**params)['results']
        genres=bezpiecznie(nazwij.api,'/genre/'+typ+'/list',**params)['genres']
        providers={}
        for row in sorted(rows,key=lambda x:(x.get('display_priorities') or {}).get('PL',999)):
            name=row['provider_name']
            providers.setdefault(name,row['provider_id'])
        names=sorted(providers,key=lambda n:zrodla.ZNANE.index(n) if n in zrodla.ZNANE else 999)
        opts=dict(providers=[dict(id=providers[n],name=n) for n in names],genres=genres)
        with blok:
            vod_cache[typ]=(time.time(),opts)
    return dict(opts,platformy=zrodla.konfig()['platformy'])


def vod_lista(d):
    from datetime import date
    opts=vod_opcje(d)
    typ=d.get('type','movie')
    ids=d.get('providers',[])
    genre=d.get('genre',0)
    page=d.get('page',1)
    sort=d.get('sort','popularity.desc')
    if type(page)!=int or not 1<=page<=500 or sort not in ('popularity.desc','date.desc','date.asc','vote_average.desc'):
        raise Blad('Sprawdź numer strony i kolejność.')
    valid={x['id'] for x in opts['providers']}
    if not isinstance(ids,list) or any(type(i)!=int or i not in valid for i in ids) or len(ids)>len(valid):
        raise Blad('Odśwież listę platform.')
    if type(genre)!=int or genre and genre not in {g['id'] for g in opts['genres']}:
        raise Blad('Wybierz właściwy gatunek.')
    field='primary_release_date' if typ=='movie' else 'first_air_date'
    params=dict(language='pl-PL',watch_region='PL',with_watch_monetization_types='flatrate',
                include_adult='false',sort_by=sort.replace('date.',field+'.'))
    if ids:
        params['with_watch_providers']='|'.join(map(str,ids))
    if genre:
        params['with_genres']=genre
    if sort=='vote_average.desc':
        params['vote_count.gte']=20
    try:
        start=date.fromisoformat(d['from']) if d.get('from') else date.min
        end=date.fromisoformat(d['to']) if d.get('to') else date.today()
    except (TypeError,ValueError):
        raise Blad('Wpisz poprawne daty premier.')
    if start>end:
        raise Blad('Data początkowa jest późniejsza niż końcowa.')
    if start!=date.min:
        params[field+'.gte']=start.isoformat()
    params[field+'.lte']=min(end,date.today()).isoformat()
    return katalog(porcja('/discover/'+typ,page,d.get('size',20),**params),typ,page)


def vod_dostep(d):
    ids=d.get('ids',[])
    if not isinstance(ids,list) or len(ids)>20 or any(type(i)!=int for i in ids):
        raise Blad('Nieprawidłowa lista tytułów.')
    with blok:
        keys=[i for i in dict.fromkeys(ids) if str(i) in trafienia]
    def oferta(i):
        with blok:
            t, g=vod_oferty.get(i,(0,None))
        if g is not None and time.time()-t<CO_ILE:
            return i,g
        try:
            data=nazwij.api('/%s/%d/watch/providers'%('tv' if i<0 else 'movie',abs(i)))
            g=dostep({'watch/providers':data,'release_dates':{'results':[]}})
        except (nazwij.Niepewne,KeyError,TypeError):
            return i,None
        with blok:
            vod_oferty[i]=(time.time(),g)
            if len(vod_oferty)>1200:
                vod_oferty.pop(next(iter(vod_oferty)))
        return i,g
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return dict(pool.map(oferta,keys))


def oznacz(d):
    ident, stan = str(d.get('id')), d.get('stan')
    if stan not in ('chce', 'ignoruj', ''):
        raise Blad('Nieprawidłowe dane.')
    with blok:
        o = oznaczone()
        w = o.get(ident)
        f = w['film'] if w else trafienia.get(ident) or next((f for m in jsony.wczytaj(PLIK, {}).values() for f in m['filmy'] if str(f['id']) == ident), None)
        if not f:
            raise Blad('Nie ma takiego filmu. Odśwież stronę.')
        if not stan:
            o.pop(ident, None)
            trafienia[ident] = f  # zeby dalo sie cofnac usuniecie
        elif not w or w['stan'] != stan:
            o[ident] = {'stan': stan, 'film': f, 'kiedy': int(time.time()), 'etap': None}
        zapisz_oznaczone(o)
    if stan!='chce':
        with kino_ex.db() as c:
            c.execute('delete from queue where f=?',(ident,))
            c.execute('delete from scan_new where f=?',(ident,))
            c.execute('delete from prefs where k=?',('notify:'+ident,))
            c.execute('update seen set fresh=0 where f=?',(ident,))
    if stan == 'chce':
        with contextlib.suppress(nazwij.Niepewne):  # gdy TMDB nie odpowiada, sprawdzi to petla
            zapisz_dostep(int(ident), sprawdz_dostep(int(ident)))
    return dict(ile(), film=(oznaczone().get(ident) or {}).get('gdzie'))


def ile():
    o = oznaczone()
    return {'chce': sum(w['stan'] == 'chce' for w in o.values()), 'ignoruj': sum(w['stan'] == 'ignoruj' for w in o.values()), 'nowe': nowe()}


english_cache = {}

def english_title(ident):
    with blok:
        cached=english_cache.get(ident)
        if cached and time.time()<cached[0]:
            return cached[1]
    tv=ident<0
    key='name' if tv else 'title'
    try:
        data=nazwij.api('/%s/%d'%('tv' if tv else 'movie',abs(ident)),
                        language='en-US',append_to_response='translations')
        entries=[r for r in data.get('translations',{}).get('translations',[])
                 if r.get('iso_639_1')=='en' and (r.get('data') or {}).get(key)]
        entries.sort(key=lambda r:{'US':0,'GB':1}.get(r.get('iso_3166_1'),2))
        title=(entries[0]['data'][key] if entries else
               data.get('original_'+key) if data.get('original_language')=='en' else
               data.get(key) if data.get(key)!=data.get('original_'+key) else '') or ''
        ttl=86400
    except (nazwij.Niepewne,ValueError,TypeError,AttributeError):
        title,ttl='',120
    with blok:
        english_cache[ident]=(time.time()+ttl,title.strip())
        if len(english_cache)>2000:
            english_cache.pop(next(iter(english_cache)))
    return title.strip()

def english_watch(d):
    ids=d.get('ids',[])
    if not isinstance(ids,list) or len(ids)>20 or any(type(i)!=int for i in ids):
        raise Blad('Nieprawidłowa lista tytułów.')
    with blok:
        saved=oznaczone()
        keys=[i for i in dict.fromkeys(ids) if saved.get(str(i),{}).get('stan')=='chce']
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        return dict(zip(keys,pool.map(english_title,keys)))

def lista(d):
    """Obserwowane i ignorowane. Po pokazaniu strona wola to z widziane=true i znacznik nowosci znika."""
    mam = moje()
    with blok:
        o = oznaczone()
        w = [dict(x['film'], mam=w_bibliotece(x['film'], mam), stan=x['stan'], kiedy=x['kiedy'], gdzie=x.get('gdzie'), sprawdzono=x.get('sprawdzono'),
                  nowe=bool(x.get('nowe')), wiesci=x.get('wiesci', [])[::-1]) for x in o.values()]
        if d.get('widziane') is True and any(x.pop('nowe', False) for x in list(o.values())):
            for x in o.values():
                x.pop('nowe', None)
            zapisz_oznaczone(o)
    return dict(ile(), filmy=w, platformy=zrodla.konfig()['platformy'], mail=bool(alerty.mail_konfig().get('wl')), dzis=time.strftime('%F'))


def sprawdz_teraz(d):
    n, w = bezpiecznie(obchod, 60)
    return 'Sprawdzono filmy: %d. %s' % (n, 'Nowe wiadomości: %d.' % w if w else 'Nic nowego.') if n else 'Wszystko było sprawdzane przed chwilą.'


# ---------- dostepnosc calego miesiaca ----------
def dostepnosc(d):
    """Dla ikonek przy plakatach. Osobno od listy, bo to jedno pytanie do TMDB na kazdy film."""
    p = pokaz(d)
    filmy, teraz = p['filmy'] + p['poprzednie'], time.time()
    dawno = time.strftime('%F', time.localtime(teraz - 730 * 86400))
    with blok:
        c = jsony.wczytaj(DOSTEP, {})

    def swieze(f):
        w = c.get(str(f['id']))
        return w and 0 <= teraz - w['t'] < (7 * 86400 if f['data'] < dawno else CO_ILE)

    def sprawdz(f):
        try:
            return str(f['id']), {'t': int(teraz), 'g': sprawdz_dostep(f['id'])}
        except nazwij.Niepewne:
            return None
    brak = [f for f in filmy if not swieze(f)]
    if brak:
        with concurrent.futures.ThreadPoolExecutor(6) as w:
            nowe_dane = dict(filter(None, w.map(sprawdz, brak)))
        with blok:
            c = {k: v for k, v in jsony.wczytaj(DOSTEP, {}).items() if teraz - v['t'] < 90 * 86400}
            c.update(nowe_dane)
            jsony.zapisz(DOSTEP, c)
    wlasne, bledy = zrodla.znajdz(filmy)
    return {'filmy': {f['id']: {'gdzie': c.get(str(f['id']), {}).get('g'), 'zrodla': wlasne.get(f['id'], [])} for f in filmy},
            'brakuje': sum(str(f['id']) not in c for f in filmy), 'platformy': p['platformy'], 'bledy': bledy}


# ---------- plakaty ----------
LIMIT_OKLADEK = 300_000_000
nowe_okladki = 0


def _sprzataj_okladki(katalog_, limit):
    """Gdy okladki zajmuja wiecej niz limit, usuwa najdawniej uzywane. Data pliku to dzien ostatniego uzycia."""
    l = []
    with os.scandir(katalog_) as pliki:
        for x in pliki:
            with contextlib.suppress(FileNotFoundError):
                s = x.stat()
                l.append((s.st_mtime, s.st_size, x.path))
    razem = sum(x[1] for x in l)
    if razem <= limit:
        return
    for _, ile_, p in sorted(l):
        if razem <= limit * .9:
            break
        with contextlib.suppress(FileNotFoundError):
            os.remove(p)
        razem -= ile_


def plakat(nazwa):
    """Plakat (jpg) albo logo portalu (png) z TMDB, zapamietane na dysku. nazwa pochodzi z adresu."""
    if not re.fullmatch(r'[A-Za-z0-9]{10,60}\.(jpg|png)', nazwa):
        raise Blad('Nie ma takiego plakatu.')
    p = os.path.join(biblioteka.PLAKATY, 'tmdb', nazwa)
    with contextlib.suppress(FileNotFoundError):
        with open(p, 'rb') as f:
            b = f.read()
        if time.time() - os.stat(p).st_mtime > 86400:
            os.utime(p)
        return b
    try:
        with urllib.request.urlopen((OBRAZY.replace('w342', 'w154') if nazwa.endswith('.png') else OBRAZY) + nazwa, timeout=10) as r:
            b = r.read(2_000_000)
    except (OSError, urllib.error.URLError):
        raise Blad('Nie udało się pobrać plakatu.')
    if b[:2] != (b'\x89P' if nazwa.endswith('.png') else b'\xff\xd8'):
        raise Blad('Nie ma takiego plakatu.')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = '%s.%d' % (p, threading.get_ident())
    with open(tmp, 'wb') as f:
        f.write(b)
    os.replace(tmp, p)
    global nowe_okladki
    nowe_okladki += 1
    if nowe_okladki % 100 == 1:
        _sprzataj_okladki(os.path.dirname(p), LIMIT_OKLADEK)
    return b


# ---------- ekran telewizora: listy z filtrami, portale, oceny krytykow ----------
KRYTYCY = os.path.join(DANE, 'kino-krytycy.json')
HULU = 15                       # nie dziala w Polsce, wiec pokazujemy jego oferte w USA
TV_DNI = 60                     # tyle dni od premiery film liczy sie jako grany w kinach
RT, METACRITIC, TOMATOMETR = 'Q105584', 'Q150248', 'Q108403393'
tv_pamiec = {}
LISTA_WAZNA, LISTA_ZAPAS, ILE_LIST = 86400, 7 * 86400, 200


def tv_portale(d=None):
    """Wszystkie portale z Polski (filmy i seriale razem) oraz Hulu z USA, z logami."""
    with blok:
        stamp, w = tv_pamiec.get('portale', (0, None))
    if not w or time.time()-stamp > 86400:
        l = {}
        for typ in ('movie', 'tv'):
            for x in bezpiecznie(nazwij.api, '/watch/providers/'+typ, watch_region='PL', language='pl-PL')['results']:
                l.setdefault(x['provider_id'], ((x.get('display_priorities') or {}).get('PL', 999), x))
        for x in bezpiecznie(nazwij.api, '/watch/providers/movie', watch_region='US')['results']:
            if x['provider_id'] == HULU:
                l[HULU] = (999, x)
        w = [dict(id=x['provider_id'], name=x['provider_name'], logo=(x.get('logo_path') or '').lstrip('/')) for _, x in sorted(l.values(), key=lambda p: (p[0], p[1]['provider_name']))]
        with blok:
            tv_pamiec['portale'] = (time.time(), w)
    return {'portale': w}


def _polska(x):
    """Baner w oknie filmu: 'tak' (polski jezyk albo sama Polska), 'wspol' (Polska obok innych krajow) albo ''."""
    kraje = {c.get('iso_3166_1') for c in x.get('production_countries') or []} | set(x.get('origin_country') or [])
    po_polsku = x.get('original_language') == 'pl'
    if 'PL' not in kraje and (kraje or not po_polsku):
        return ''
    return 'tak' if po_polsku or kraje == {'PL'} else 'wspol'


def tv_film(d):
    """Pelny opis filmu albo serialu (ujemny numer): obsada ze zdjeciami, oceny z serwisow i dostepnosc z logami platform."""
    ident = d.get('id')
    if type(ident) is not int or not ident:
        raise Blad('Nie ma takiego filmu.')
    tv = ident < 0
    x = bezpiecznie(nazwij.api, '/%s/%d' % ('tv' if tv else 'movie', abs(ident)), language='pl-PL', include_video_language='pl,en',
                    append_to_response='videos,external_ids,watch/providers,' + ('aggregate_credits' if tv else 'credits,release_dates'))
    lista_, k = (lambda *s: ((x.get(s[0]) or {}).get(s[1]) or [])), 'aggregate_credits' if tv else 'credits'
    zw = [v for v in lista_('videos', 'results') if v.get('site') == 'YouTube' and v.get('type') in ('Trailer', 'Teaser') and re.fullmatch(r'[\w-]{11}', v.get('key') or '')]
    zw.sort(key=lambda v: (v.get('iso_639_1') != 'pl', v['type'] != 'Trailer', not v.get('official')))
    zdjecie = lambda p: p.lstrip('/') if p and re.fullmatch(r'/[A-Za-z0-9]{10,60}\.(?:jpg|png)', p) else ''
    pl = ((x.get('watch/providers') or {}).get('results') or {}).get('PL') or {}
    try:
        oceny = bazy.oceny(ident, (x.get('external_ids') or {}).get('imdb_id') or x.get('imdb_id'))
    except Blad:
        oceny = []  # limit albo przerwa w OMDb; reszta opisu i tak jest przydatna
    czas = x.get('runtime') or next(iter(x.get('episode_run_time') or []), 0)
    ekipa = lambda *z: list(dict.fromkeys(o['name'] for o in lista_(k, 'crew') if o.get('job') in z))[:3]
    return {'opis': x.get('overview') or '', 'haslo': x.get('tagline') or '', 'minuty': czas or 0, 'sezony': x.get('number_of_seasons') or 0,
            'rezyseria': [o['name'] for o in x.get('created_by') or []][:3] if tv else ekipa('Director'), 'scenariusz': [] if tv else ekipa('Screenplay', 'Writer'),
            'kraje': [c['iso_3166_1'] for c in x.get('production_countries') or []][:4], 'polska': _polska(x), 'ocena': x.get('vote_average') or 0, 'glosy': x.get('vote_count') or 0, 'oceny': oceny,
            'obsada': [{'imie': o['name'], 'rola': (o.get('roles') or [{}])[0].get('character') or '' if tv else o.get('character') or '', 'foto': zdjecie(o.get('profile_path'))}
                       for o in lista_(k, 'cast')[:16]],
            'zwiastun': zw[0]['key'] if zw else '', 'gdzie': dostep({'release_dates': {'results': []}, **x, 'watch/providers': {'results': {'PL': pl}}}),
            'loga': {p['provider_name']: zdjecie(p.get('logo_path')) for r in ('flatrate', 'free', 'ads', 'rent', 'buy') for p in pl.get(r) or []}}


def _plik_listy(d):
    """Osobny plik na kazdy zestaw filtrow. Kolejnosc portali nie ma znaczenia."""
    ids = d.get('providers') if d.get('co') == 'vod' else []
    k = [d.get('co'), d.get('type', 'movie'), d.get('page', 1), d.get('size', 100), *(d.get(x) or 0 for x in ('genre', 'rok', 'miesiac', 'ocena')), sorted(set(ids or []))] + ['PL'] * (d.get('polskie') is True)
    return os.path.join(LISTY, hashlib.sha256(json.dumps(k).encode()).hexdigest()[:32] + '.json')


def _z_dysku(w):
    """Zapisana lista z biezacym stanem: co jest w bibliotece, co na liscie zyczen i jakie platformy sa wlaczone."""
    mam, wyniki = moje(), []
    with blok:
        saved = oznaczone()
        for f in w['results']:
            row = {k: v for k, v in f.items() if k != 'skad'}
            trafienia.pop(str(f['id']), None)
            trafienia[str(f['id'])] = row
            wyniki.append(dict(f, stan=saved.get(str(f['id']), {}).get('stan', ''), mam=w_bibliotece(f, mam)))
        while len(trafienia) > 1000:
            trafienia.pop(next(iter(trafienia)))
    return dict(w, results=wyniki, platformy=zrodla.konfig()['platformy'])


def _zapisz_liste(p, w):
    czyste = dict(page=w['page'], pages=w['pages'], total=w['total'], results=[{k: v for k, v in f.items() if k not in ('stan', 'mam')} for f in w['results']])
    with contextlib.suppress(OSError), blok:
        os.makedirs(LISTY, mode=0o700, exist_ok=True)
        jsony.zapisz(p, czyste)
        pliki = sorted(glob.glob(os.path.join(LISTY, '*.json')), key=os.path.getmtime)
        for i, x in enumerate(pliki):
            if len(pliki) - i > ILE_LIST or time.time() - os.path.getmtime(x) > LISTA_ZAPAS:
                os.remove(x)


def tv_lista(d):
    """Lista z dysku, najwyzej raz na dobe pobierana od nowa. Gdy TMDB nie odpowiada, wystarcza lista sprzed kilku dni."""
    try:
        p = _plik_listy(d)
    except TypeError:
        raise Blad('Nieprawidłowe dane.')
    wiek, w = LISTA_ZAPAS, None
    with contextlib.suppress(OSError, ValueError):
        wiek, w = time.time() - os.path.getmtime(p), jsony.wczytaj(p)
    if w and 0 <= wiek < LISTA_WAZNA:
        return _z_dysku(w)
    try:
        nowa = _tv_lista(d)
    except Blad:
        if w and 0 <= wiek < LISTA_ZAPAS:
            return _z_dysku(w)
        raise
    if nowa['results']:
        _zapisz_liste(p, nowa)
    return nowa


def _tv_lista(d):
    """co: kina, vod albo wszystko (seriale nie maja kin). Filtry (genre, rok, miesiac, ocena, polskie) mozna pominac."""
    from datetime import date, timedelta
    co, typ, page, size = d.get('co'), d.get('type', 'movie'), d.get('page', 1), d.get('size', 100)
    genre, rok, m, ocena = (d.get(k) or 0 for k in ('genre', 'rok', 'miesiac', 'ocena'))
    dzis = date.today()
    if co not in ('kina', 'vod', 'wszystko') or typ not in ('movie', 'tv') or (typ == 'tv' and co == 'kina') or any(type(x) is not int for x in (genre, rok, m, ocena, page)) \
            or not 1 <= page <= 500 or not 0 <= m <= 12 or not 0 <= ocena <= 9 or rok and not 1900 <= rok <= dzis.year+2 or m and not rok:
        raise Blad('Nieprawidłowe dane.')
    nazwy = {g['id']: g['name'] for g in vod_opcje({'type': typ})['genres']}
    if genre and genre not in nazwy:
        raise Blad('Wybierz właściwy gatunek.')
    wspolne = dict(language='pl-PL', include_adult='false', sort_by='popularity.desc')
    if genre:
        wspolne['with_genres'] = genre
    if d.get('polskie') is True:
        wspolne['with_origin_country'] = 'PL'
    if ocena:
        wspolne.update({'vote_average.gte': ocena, 'vote_count.gte': 10})
    od, do = zakres(rok, m) if m else ('%d-01-01' % rok, '%d-12-31' % rok) if rok else ('', '')
    pytania = []
    if co in ('kina', 'wszystko') and typ == 'movie':
        q = {'region': 'PL', 'with_release_type': '2|3', 'release_date.gte': str(dzis-timedelta(TV_DNI)), 'release_date.lte': str(dzis)}
        if co == 'wszystko' and rok:
            q['primary_release_year'] = rok
        elif rok:
            q.update({'release_date.gte': od, 'release_date.lte': do})
        pytania.append(('kino', dict(wspolne, **q)))
    if co in ('vod', 'wszystko'):
        pole = 'primary_release_date' if typ == 'movie' else 'first_air_date'
        q = {pole+'.lte': min(do or str(dzis), str(dzis))}
        if od:
            q[pole+'.gte'] = od
        if co == 'wszystko':
            pytania.append(('vod', dict(wspolne, watch_region='PL', with_watch_monetization_types='flatrate|free|ads', **q)))
        else:
            ids = d.get('providers')
            if not isinstance(ids, list) or not ids or any(type(i) is not int for i in ids) or not set(ids) <= {p['id'] for p in tv_portale()['portale']}:
                raise Blad('Najpierw zaznacz portale, z których chcesz zobaczyć wyniki.')
            for kraj, l in (('PL', [i for i in ids if i != HULU]), ('US', [HULU] if HULU in ids else [])):
                if l:
                    pytania.append(('vod', dict(wspolne, watch_region=kraj, with_watch_providers='|'.join(map(str, l)), **q)))
        if od and od > str(dzis):
            pytania = [p for p in pytania if p[0] == 'kino']
    ile_na = size//len(pytania) if pytania else size
    rows, stron, razem = {}, 0, 0
    for skad, q in pytania:
        w = porcja('/discover/'+typ, page, ile_na, **q)
        for x in w['results']:
            rows.setdefault(x['id'], dict(x, skad=[]))['skad'].append(skad)
        stron, razem = max(stron, w['total_pages']), razem+(w.get('total_results') or 0)
    lista_ = sorted(rows.values(), key=lambda x: -(x.get('popularity') or 0))
    w = katalog({'results': lista_, 'total_pages': stron, 'total_results': razem}, typ, page)
    obce = [f['id'] for f in w['results'] if not lacinka(f['tytul'])]  # np. tytuly zapisane pismem hindi
    with concurrent.futures.ThreadPoolExecutor(5) as pool:
        lacinskie = dict(zip(obce, pool.map(english_title, obce)))
    zrodlo = {(-x['id'] if typ == 'tv' else x['id']): x for x in lista_}
    for f in w['results']:
        x = zrodlo[f['id']]
        zmiany = {'gatunki': [nazwy[g] for g in x.get('genre_ids', []) if g in nazwy]}
        if lacinskie.get(f['id']):
            zmiany.update(tytul=lacinskie[f['id']], oryginal=f['oryginal'] or f['tytul'])
        with blok:
            if str(f['id']) in trafienia:
                trafienia[str(f['id'])].update(zmiany)
        f.update(zmiany, skad=x['skad'])
    return w


def _wikidata(ids):
    """{id: procent} z Rotten Tomatoes (Tomatometr), a gdy go nie ma, z Metacritic."""
    w = {}
    for prop, l in (('P4947', [i for i in ids if i > 0]), ('P4983', [-i for i in ids if i < 0])):
        if not l:
            continue
        q = 'SELECT ?t ?by ?m ?s WHERE { VALUES ?t { %s } ?i wdt:%s ?t; p:P444 ?st. ?st ps:P444 ?s; pq:P447 ?by. VALUES ?by { wd:%s wd:%s } OPTIONAL { ?st pq:P459 ?m } }' % (' '.join('"%d"' % i for i in l), prop, RT, METACRITIC)
        znak, meta = 1 if prop == 'P4947' else -1, {}
        for x in bazy.pytaj(bazy.WIKIDATA, {'format': 'json', 'query': q}).get('results', {}).get('bindings', []):
            i, s, metoda = znak*int(x['t']['value']), x['s']['value'], x.get('m', {}).get('value', '').split('/')[-1]
            if x['by']['value'].endswith('/'+RT):
                z = re.fullmatch(r'(\d{1,3}) ?%', s, re.A)
                if z and int(z[1]) <= 100 and metoda in ('', TOMATOMETR):
                    w[i] = int(z[1])
            else:
                z = re.fullmatch(r'(\d{1,3})/100', s, re.A)
                if z and int(z[1]) <= 100:
                    meta[i] = int(z[1])
        w = {**meta, **w}
    return w


def _omdb(ident, u):
    x = nazwij.api('/tv/%d/external_ids' % -ident if ident < 0 else '/movie/%d' % ident)
    imdb = x.get('imdb_id') or ''
    oceny = dict(bazy.omdb(ident, imdb, u)['oceny']) if re.fullmatch(r'tt\d{7,10}', imdb, re.A) else {}
    z = re.match(r'(\d{1,3})(?:%|/100)$', oceny.get('Rotten Tomatoes') or oceny.get('Metacritic') or '')
    return int(z[1]) if z else None


def tv_krytycy(d):
    """Oceny krytykow w procentach: biblioteka, Wikidata, a gdy wlaczono OMDb, takze ono (po 20 na raz; reszta=true znaczy, ze warto zapytac jeszcze raz)."""
    ids = d.get('ids')
    if not isinstance(ids, list) or len(ids) > 100 or any(type(i) is not int or not i for i in ids):
        raise Blad('Nieprawidłowa lista tytułów.')
    ids, teraz = list(dict.fromkeys(ids)), time.time()
    with blok:
        p = jsony.wczytaj(KRYTYCY, {})
    nowe_, u = {}, bazy.konfig().get('omdb')

    def wpis(i):
        w = nowe_.get(i) or p.get(str(i))
        return w if w and 0 <= teraz-w['t'] < (14 if w['v'] is not None else 2)*86400 else None
    brak = [i for i in ids if not wpis(i)]
    if brak:
        with contextlib.suppress(Blad, KeyError, ValueError):
            w = _wikidata(brak)
            nowe_.update({i: {'t': int(teraz), 'v': w.get(i)} for i in brak})
    czeka = [i for i in ids if u and wpis(i) and wpis(i)['v'] is None and not wpis(i).get('o')]

    def dopytaj(i):
        try:
            return i, {'t': int(teraz), 'v': _omdb(i, u), 'o': True}
        except (Blad, nazwij.Niepewne, KeyError, TypeError, ValueError):
            return i, None
    if czeka:
        with concurrent.futures.ThreadPoolExecutor(5) as pool:
            w = {i: x for i, x in pool.map(dopytaj, czeka[:20]) if x}
        nowe_.update(w)
        czeka = czeka[20:] if w else []
    if nowe_:
        with blok:
            p = {k: x for k, x in jsony.wczytaj(KRYTYCY, {}).items() if teraz-x['t'] < 60*86400}
            p.update({str(i): x for i, x in nowe_.items()})
            os.makedirs(DANE, mode=0o700, exist_ok=True)
            jsony.zapisz(KRYTYCY, p)
    wlasne = {k: f['krytycy'] for f in jsony.wczytaj(biblioteka.PLIK, {}).get('filmy', []) if f.get('krytycy') is not None for k in f.get('klucze', []) if k.startswith('t:')}
    return {'oceny': {i: wlasne.get('t:%d' % i, (wpis(i) or {}).get('v')) for i in ids}, 'reszta': bool(czeka)}


def tv_stan(d=None):
    """Drobna linijka pod nazwa serwera. Moc i napiecie mierzy wtyczka, licznik bajtow jest z karty z domyslna trasa."""
    import socket
    import wtyczki
    karta, ip, rx, tx = '', '', None, None
    with contextlib.suppress(OSError, ValueError, IndexError):
        with open('/proc/net/route') as f:
            trasy = [x.split() for x in f.readlines()[1:]]
        karta = min((int(x[6]), x[0]) for x in trasy if x[1] == '00000000')[1]
        rx, tx = (int(open('/sys/class/net/%s/statistics/%s_bytes' % (karta, k)).read()) for k in ('rx', 'tx'))
    with contextlib.suppress(OSError), socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.connect(('192.0.2.1', 9))  # nic nie wysyla, wybiera tylko nasz adres
        ip = s.getsockname()[0]
    p = wtyczki.pulpit() or {}
    ok = p.get('ok') is True
    return {'nazwa': socket.gethostname(), 'ip': ip, 'karta': karta, 'rx': rx, 'tx': tx, 't': time.monotonic(),
            'moc': p.get('moc') if ok else None, 'napiecie': p.get('napiecie') if ok else None}


GET = {}
import kino_ex
POST = {'/api/tv-lista': tv_lista, '/api/tv-film': tv_film, '/api/tv-portale': tv_portale, '/api/tv-krytycy': tv_krytycy, '/api/tv-stan': tv_stan, '/api/kino-en':english_watch, '/api/notify-settings':kino_ex.options, '/api/vod-opcje':vod_opcje, '/api/vod-lista':vod_lista, '/api/vod-dostep':vod_dostep, '/api/kino-szukaj': szukaj, '/api/kino-ex': kino_ex.status, '/api/kino': pokaz, '/api/kino-film': film, '/api/kino-oznacz': oznacz, '/api/kino-moje': lista, '/api/kino-sprawdz': sprawdz_teraz, '/api/kino-dostep': dostepnosc, **zrodla.POST, **bazy.POST}
