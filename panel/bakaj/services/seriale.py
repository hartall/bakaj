"""Szukaj seriali: torrenty z Ex-Torrenty ulozone wedlug sezonow i odcinkow. Niezalezne od Listy zyczen; korzysta tylko z jej zapisanej sesji.

Serial, sezony i odcinki pochodza z TMDB. Wyszukiwarka Ex-Torrenty nie wyrownuje polskich liter ani znakow przestankowych,
wiec pytamy dokladnymi tytulami, a sezon i odcinki czytamy z nazw (bakaj.core.odcinki).
"""
import base64, contextlib, json, re, threading, time
import historia, kino, nazwij, torrenty
from bakaj.core import odcinki
from bakaj.core.bledy import Blad

kino_ex = kino.kino_ex
KATEGORIE = {829: 'Seriale polskie', 922: 'Seriale zagraniczne', 29: 'Anime', 642: 'Bajki'}
MIESZANE = {642}                 # sa tu tez filmy, wiec bez sezonu albo odcinka w nazwie torrent odpada
NA_STRONE, STRON, ZAPYTAN = 100, 5, 10
WAZNE, WAZNE_TMDB = 900, 6 * 3600
KRAJE = {'us': 'US', 'usa': 'US', 'uk': 'GB', 'gb': 'GB', 'pl': 'PL', 'au': 'AU', 'ca': 'CA', 'nz': 'NZ'}
ROK = re.compile(r'(?<!\d)(?:19\d\d|20[0-4]\d)(?![\dxp])')
JAKOSC = re.compile(r'(?i)(?<![a-z0-9])(?:m?2160p?|m?1080[pi]?|m?720p?|576p|480p|4k|uhd|hdr10\+?|hdr|dolby[ .-]?vision|dv|web[ .-]?(?:dl|rip)|blu[ .-]?ray|bdrip|brrip|remux|hdtv|tvrip|dvdrip|[hx][ .]?26[45]|hevc|xvid|lektor|dubbing|napisy|multi)(?![a-z0-9])')
blok, szuka = threading.RLock(), threading.Lock()
opisy, sezony_tmdb, wyniki, pliki = {}, {}, {}, {}


def zapamietaj(gdzie, klucz, w, ile):
    with blok:
        gdzie.pop(klucz, None)
        gdzie[klucz] = (time.time(), w)
        while len(gdzie) > ile:
            gdzie.pop(next(iter(gdzie)))
    return w


def pamiec(gdzie, klucz, waznosc):
    with blok:
        t, w = gdzie.get(klucz, (0, None))
    return w if 0 <= time.time() - t < waznosc else None


# ---------- TMDB ----------
def serial(ident):
    """Tytuly we wszystkich jezykach, kraje, lata i sezony serialu; ident jest ujemny jak w kino.py."""
    if type(ident) is not int or ident >= 0:
        raise Blad('Nie ma takiego serialu.')
    w = pamiec(opisy, ident, WAZNE_TMDB)
    if w:
        return w
    x = kino.bezpiecznie(nazwij.api, '/tv/%d' % -ident, language='pl-PL', append_to_response='translations,alternative_titles')
    tl = {t.get('iso_639_1'): (t.get('data') or {}).get('name') for t in sorted((x.get('translations') or {}).get('translations') or [], key=lambda t: t.get('iso_3166_1') not in ('US', 'PL'), reverse=True)}
    glowne = [t for t in dict.fromkeys((x.get('name'), tl.get('pl'), tl.get('en'), x.get('original_name'))) if t]
    inne = [t.get('title') for t in (x.get('alternative_titles') or {}).get('results') or []] + list(tl.values())
    znane = {nazwij.norm(t) for t in glowne + inne if t} - {''}
    znane |= {nazwij.norm(t[4:]) for t in glowne + inne if t and t.lower().startswith('the ') and len(t) > 8}
    lata = [int(d[:4]) for d in [x.get('first_air_date') or '', x.get('last_air_date') or ''] + [s.get('air_date') or '' for s in x.get('seasons') or []] if d[:4].isdigit()]
    if x.get('in_production') or (x.get('next_episode_to_air') or {}):
        lata.append(time.localtime().tm_year)
    w = {'id': ident, 'tytul': glowne[0] if glowne else '', 'pytania': [t for t in glowne if kino.lacinka(t)], 'znane': znane, 'w_tytulach': set(ROK.findall(' '.join(filter(None, glowne + inne)))),
         'kraje': set(x.get('origin_country') or []), 'lata': (min(lata) - 1, max(lata) + 1) if lata else None, 'rok': min(lata) if lata else None,
         'sezony': [{'nr': s['season_number'], 'nazwa': s.get('name') or '', 'ile': s.get('episode_count') or 0, 'data': s.get('air_date') or ''}
                    for s in sorted(x.get('seasons') or [], key=lambda s: (not s.get('season_number'), s.get('season_number') or 0)) if type(s.get('season_number')) is int and s.get('episode_count')]}
    return zapamietaj(opisy, ident, w, 60)


def odcinki_sezonu(ident, nr):
    w = pamiec(sezony_tmdb, (ident, nr), WAZNE_TMDB)
    if w is None:
        x = kino.bezpiecznie(nazwij.api, '/tv/%d/season/%d' % (-ident, nr), language='pl-PL')
        w = zapamietaj(sezony_tmdb, (ident, nr), [{'nr': o['episode_number'], 'tytul': o.get('name') or '', 'data': o.get('air_date') or ''} for o in x.get('episodes') or [] if type(o.get('episode_number')) is int], 120)
    return w


# ---------- dopasowanie tytulu ----------
def tytul_pasuje(nazwa, miejsce, kategoria, s):
    """2: na pewno ten serial, 1: mozliwe, 0: inny. Porownuje caly tytul, a nie jego poczatek."""
    t = nazwa[:miejsce] if miejsce is not None else nazwa
    t = re.sub(r'^\s*(?:\[[^\]]*\]\s*)+', '', t)
    lata = {int(m[0]) for m in ROK.finditer(t) if m.start() and m[0] not in s['w_tytulach']}
    if lata and s['lata'] and not any(s['lata'][0] <= r <= s['lata'][1] for r in lata):
        return 0
    if ' ' not in t.strip():
        t = re.sub(r'[._]', ' ', t)
    j = JAKOSC.search(t)
    if j and j.start():
        t = t[:j.start()]
    ucieta = re.split(r'[(\[{]|\*\s*(?=(?:19|20)\d\d|rok\b)', t, flags=re.I)[0]
    znane, wynik = s['znane'], 0

    def znany(k):
        k = k.strip(' .-*')
        for k in (k, re.sub(r'[\s.]+(?:19|20)\d\d(?:\s*-\s*(?:(?:19|20)\d\d)?)?$', '', k)):
            n = nazwij.norm(k)
            if n in znane:
                return True
            m = re.fullmatch(r'(.+)[ .]([A-Za-z]{2,3})', k)
            kraj = m and KRAJE.get(m[2].lower())
            if kraj and nazwij.norm(m[1]) in znane:
                return kraj in s['kraje'] or not s['kraje'] and kraj != 'PL' or kraj == 'PL' and kategoria != 829  # "PL" bywa tylko jezykiem
        return False

    if znany(ucieta) or any(nazwij.norm(ucieta) == a + b for a in znane if nazwij.norm(ucieta).startswith(a) for b in znane if a != b):
        return 2
    for cz in re.split(r'\s*[/|]\s*|\s+aka\s+', ucieta, flags=re.I):
        if znany(cz):
            return 2
        for wzor in (r'\s+-+\s*|\s*-+\s+|\.\s+(?=[A-ZĄĆĘŁŃÓŚŹŻ])', '-'):
            p = [x for x in re.split(wzor, cz) if nazwij.norm(x)]
            if len(p) > 1:
                ile = sum(znany(x) for x in p)
                if ile == len(p):
                    return 2
                if ile and wzor != '-':
                    wynik = 1
    return wynik


# ---------- Ex-Torrenty ----------
def zapytaj(klient, q, strona=1):
    try:
        w = klient.search(q, page=strona, per_page=NA_STRONE, category=','.join(map(str, KATEGORIE)))
    except kino_ex.APIError as e:
        raise blad_api(e)
    except Exception:
        raise Blad('Nie udało się połączyć z Ex-Torrenty.')
    return w['results'], w.get('total') if type(w.get('total')) is int else len(w['results'])


def blad_api(e):
    if e.status == 429:
        kino_ex.STATE['retry'] = time.time() + (int(e.retry_after) if str(e.retry_after).isdigit() else 60)
        return Blad('Ex-Torrenty: za dużo zapytań. Spróbuj ponownie za kilka minut.')
    return Blad('Ex-Torrenty nie przyjmuje sesji. Sprawdź ją w Ustawienia → API.' if e.status in (401, 403) else 'Ex-Torrenty odpowiada błędem %d.' % e.status)


def klient():
    if not kino_ex.CONFIG.is_file():
        raise Blad('Skonfiguruj Ex-Torrenty w Ustawienia → API.')
    if time.time() < kino_ex.STATE.get('retry', 0):
        raise Blad('Ex-Torrenty: za dużo zapytań. Spróbuj ponownie za kilka minut.')
    try:
        return kino_ex.ExTorrenty(*json.loads(kino_ex.CONFIG.read_text()))
    except (OSError, ValueError, TypeError):
        raise Blad('Skonfiguruj Ex-Torrenty w Ustawienia → API.')


def wiersz(r, s):
    """Opis torrenta albo None, gdy to nie ten serial."""
    try:
        ident, nazwa, kat = int(r['id']), str(r['name'])[:300], int(r['category_id'])
    except (KeyError, TypeError, ValueError):
        return None
    if kat not in KATEGORIE:
        return None
    o = odcinki.rozpoznaj(nazwa)
    if o['miejsce'] is None and kat in MIESZANE:
        return None
    pewne = tytul_pasuje(nazwa, o['miejsce'], kat, s)
    if not pewne:
        return None
    zn = list(dict.fromkeys(re.sub(r'(?<=^WEB)[ .]?(?=DL|RIP)', '-', x.upper().removeprefix('M') if x[-4:].lower() in ('720p', '080p', '160p') else x.upper()) for x in JAKOSC.findall(nazwa.replace('_', ' '))))
    linie = {'2160': '4K', '2160P': '4K', 'UHD': '4K', '4K': '4K', '1080': '1080p', '1080P': '1080p', '1080I': '1080p', '720': '720p', '720P': '720p', '576P': 'SD', '480P': 'SD'}
    return {'id': ident, 'nazwa': nazwa, 'rozmiar': int(r.get('size') or 0), 'seedy': int(r.get('seeds') or 0), 'peery': int(r.get('leech') or 0), 'dodany': int(r.get('pub_date') or 0),
            'jakosc': next((linie[x] for x in zn if x in linie), ''), 'znaki': [x for x in zn if x not in linie][:6], 'pewne': pewne == 2,
            'sezony': o['sezony'], 'wszystko': o['wszystko'], 'odcinki': o['odcinki']}


def szukaj(s, sezon, odcinek=None, swieze=False):
    """{'torrenty': {id: opis}, 'niepelne': bool, 'czas'}. Wynik dla calego serialu jest pamietany, wiec zmiana sezonu nie pyta ponownie."""
    with szuka:
        w = None if swieze else pamiec(wyniki, s['id'], WAZNE)
        dokladne = []
        if odcinek:
            dokladne = ['s%02de%02d' % (sezon, odcinek)]
        elif w and w['niepelne']:
            dokladne = ['s%02d' % sezon, 'sezon %d' % sezon]
        if w and all((sezon, d) in w['pytano'] for d in dokladne):
            return w
        k, ile = klient(), 0
        w = w or {'torrenty': {}, 'niepelne': False, 'pytano': set(), 'czas': int(time.time())}

        def dodaj(rows):
            for r in rows:
                x = wiersz(r, s)
                if x:
                    w['torrenty'][x['id']] = x
        if not w['pytano']:
            tytuly = list(dict.fromkeys(' '.join(t.lower().split()[:8]) for t in s['pytania']))[:3]
            if tytuly and not tytuly[0].isascii():  # ktos mogl wpisac nazwe bez polskich liter
                tytuly.append(''.join(c if c.isascii() else odcinki.uprosc(c) for c in tytuly[0]))
            for q in tytuly:
                strona = stron = 1
                while strona <= min(stron, STRON) and ile < ZAPYTAN:
                    rows, razem = zapytaj(k, q, strona)
                    stron = -(-razem // NA_STRONE)
                    dodaj(rows)
                    strona, ile = strona + 1, ile + 1
                if strona <= stron:
                    w['niepelne'] = True
            w['pytano'].add('serial')
            if w['niepelne'] and not dokladne:
                dokladne = ['s%02d' % sezon, 'sezon %d' % sezon]
        for d in dokladne:
            if (sezon, d) not in w['pytano']:
                for t in list(dict.fromkeys(s['pytania']))[:2]:
                    dodaj(zapytaj(k, ' '.join(t.lower().split()[:6]) + ' ' + d)[0])
                w['pytano'].add((sezon, d))
        return zapamietaj(wyniki, s['id'], w, 20)


# ---------- ukladanie wedlug odcinkow ----------
def przydziel(x, s, sezon, odc):
    """(rodzaj, numery odcinkow, pewne) dla wybranego sezonu albo None. Rodzaj: 'sezon', 'kilka' (kilka sezonow), 'odcinki', 'inne' (brak oznaczenia)."""
    zwykle = [z for z in s['sezony'] if z['nr'] > 0]
    nr = [o['nr'] for o in odc]
    if x['wszystko']:
        return ('sezon' if len(zwykle) == 1 else 'kilka', [], x['pewne'] and len(zwykle) == 1) if sezon else None
    if len(x['sezony']) > 1:
        return ('kilka', [], x['pewne']) if sezon in x['sezony'] else None
    if x['sezony']:
        if x['sezony'][0] != sezon:
            return None
        if not x['odcinki'] or nr and set(nr) <= set(x['odcinki']) and len(nr) > 1:
            return 'sezon', [], x['pewne']
        if nr and min(nr) > max(x['odcinki']) and max(x['odcinki']) <= len(nr):  # TMDB liczy odcinki przez wszystkie sezony, a nazwa od nowa
            return 'odcinki', [nr[i - 1] for i in x['odcinki'] if i], x['pewne']
        return 'odcinki', x['odcinki'], x['pewne']
    if not x['odcinki']:
        return 'inne', [], False
    if not sezon:
        return None
    # sam numer odcinka, bez sezonu
    if len(zwykle) == 1:
        caly = len(nr) > 1 and set(nr) <= set(x['odcinki'])
        return 'sezon' if caly else 'odcinki', [] if caly else x['odcinki'], x['pewne']
    if nr and min(nr) > 1:
        wspolne = [n for n in x['odcinki'] if n in nr]
        return ('odcinki', wspolne, x['pewne']) if wspolne else None
    przed = sum(z['ile'] for z in zwykle if z['nr'] < sezon)
    wspolne = [nr[n - przed - 1] for n in x['odcinki'] if 0 < n - przed <= len(nr)] if przed or sezon == min(z['nr'] for z in zwykle) else []
    return ('odcinki', wspolne, False) if wspolne else None


def posiadane(s, sezon):
    """Numery odcinkow sezonu, ktore juz sa w Jellyfin."""
    with contextlib.suppress(Exception):
        return {e for j in historia.jellyfin().values() if j['serial'] and {nazwij.norm(j['tytul']), nazwij.norm(j['oryginal'])} & s['znane']
                and (not j['rok'] or not s['rok'] or abs(j['rok'] - s['rok']) <= 1) for z, e in j['odcinki'] if z == sezon}
    return set()


def pokaz(d):
    s = serial(d.get('id'))
    znane = [z['nr'] for z in s['sezony']]
    dzis = time.strftime('%F')
    sezon, odcinek = d.get('sezon'), d.get('odcinek')
    if sezon is None:
        sezon = max((z['nr'] for z in s['sezony'] if z['nr'] and z['data'] and z['data'] <= dzis), default=znane[0] if znane else 1)
    if type(sezon) is not int or not 0 <= sezon <= 99 or znane and sezon not in znane or odcinek is not None and (type(odcinek) is not int or not 0 < odcinek < 10000):
        raise Blad('Serial nie ma takiego sezonu.')
    odc = odcinki_sezonu(s['id'], sezon) if znane else []
    w = szukaj(s, sezon, odcinek, d.get('swieze') is True)
    mam, lista = posiadane(s, sezon), []
    for x in w['torrenty'].values():
        p = przydziel(x, s, sezon, odc)
        if p:
            lista.append(dict({k: x[k] for k in ('id', 'nazwa', 'rozmiar', 'seedy', 'peery', 'dodany', 'jakosc', 'znaki', 'sezony')}, rodzaj=p[0], odcinki=p[1], pewne=p[2]))
    lista.sort(key=lambda x: (x['pewne'], x['seedy'] > 0, -len(x['odcinki']), x['seedy'], x['dodany']), reverse=True)
    numery = {o['nr'] for o in odc}
    spoza = sorted({n for x in lista for n in x['odcinki']} - numery) if len(numery) < 400 else []  # odcinki, ktorych TMDB jeszcze nie zna
    odc = odc + [{'nr': n, 'tytul': '', 'data': ''} for n in spoza[:100]]
    return {'id': s['id'], 'tytul': s['tytul'], 'sezony': s['sezony'], 'sezon': sezon, 'odcinki': [dict(o, mam=o['nr'] in mam) for o in odc], 'torrenty': lista,
            'razem': len(w['torrenty']), 'niepelne': w['niepelne'], 'czas': w['czas'], 'dzis': dzis}


def dodaj(qb, d):
    """Pobiera plik .torrent i wrzuca go do hotfolderu. Plik jest pamietany, zeby pytanie o duplikat nie zuzylo drugiego pobrania z limitu konta."""
    s, ident = serial(d.get('id')), d.get('torrent')
    if type(ident) is not int or ident not in (pamiec(wyniki, s['id'], 6 * WAZNE) or {'torrenty': {}})['torrenty']:
        raise Blad('Wyniki są nieaktualne. Wyszukaj serial jeszcze raz.')
    b = pamiec(pliki, ident, WAZNE)
    if b is None:
        try:
            b = klient().download(ident)
        except kino_ex.APIError as e:
            raise blad_api(e)
        except Blad:
            raise
        except Exception:
            raise Blad('Nie udało się pobrać pliku torrent.')
        zapamietaj(pliki, ident, b, 5)
    return torrenty.dodaj(qb, {'tag': d.get('tag'), 'tresc': base64.b64encode(b).decode(), 'mimo': d.get('mimo') is True})


POST = {'/api/serial': pokaz}
