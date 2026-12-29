"""Biblioteka filmow i seriali: lista z plakatami i duplikaty. Pliki z dysku, opisy z bazy Jellyfin (tylko odczyt)."""
import contextlib, io, json, os, re, shutil, sqlite3, subprocess, threading, time, unicodedata
import codziennie, historia, nazwij
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import BIBLIOTEKA as PLIK, JELLYFIN, JELLYFIN_BAZA as BAZA, PLAKATY
from bakaj.core.wideo import FILM, wideo
from bakaj.storage import bazy as sqlite, jsony

TU = os.path.dirname(os.path.abspath(__file__))
UKRYTE = os.path.join(TU, 'biblioteka-ukryte.json')
SWIEZE = 60  # tyle sekund wynik skanu wystarcza stronie
zmiana = 0
blok = threading.Lock()
obrazy = threading.Lock()


# ---------- opis pliku ----------
JEZYK = {'pol': 'pl', 'eng': 'en', 'ger': 'de', 'deu': 'de', 'fre': 'fr', 'fra': 'fr', 'spa': 'es', 'ita': 'it', 'jpn': 'ja',
         'cze': 'cs', 'ces': 'cs', 'rus': 'ru', 'ukr': 'uk', 'kor': 'ko', 'chi': 'zh', 'zho': 'zh', 'dut': 'nl', 'nld': 'nl', 'por': 'pt'}


def jezyk(s):
    s = (s or '').lower()
    return '' if s in ('', 'und', 'mul', 'zxx') else JEZYK.get(s, s)


def opisz(sciezki, nazwa):
    """sciezki: slowniki typ, kodek, jezyk, tytul, w, h, kanaly, kolor, dv, wymuszone."""
    v = next((s for s in sciezki if s['typ'] == 'v'), None)
    dzwiek, napisy = [s for s in sciezki if s['typ'] == 'a'], [s for s in sciezki if s['typ'] == 's']
    w, h = (v['w'] or 0, v['h'] or 0) if v else (0, 0)
    miara = max(w, h * 16 / 9)
    o = {'w': w, 'h': h, 'jakosc': '4K' if miara >= 3200 else 'Full HD' if miara >= 1700 else 'HD' if miara >= 1200 else 'SD' if miara else '',
         'obraz': 'Dolby Vision' if v and v['dv'] else {'smpte2084': 'HDR', 'arib-std-b67': 'HLG'}.get(v and v['kolor'], 'SDR' if v else ''),
         'kodek': {'hevc': 'H.265', 'h264': 'H.264', 'av1': 'AV1', 'mpeg4': 'MPEG-4'}.get(v and v['kodek'], (v and v['kodek'] or '').upper()),
         'dzwiek': [{'jezyk': jezyk(s['jezyk']), 'kanaly': s['kanaly'] or 0} for s in dzwiek]}
    pl = [s for s in dzwiek if jezyk(s['jezyk']) == 'pl']
    tekst = ' '.join([nazwa] + [s['tytul'] or '' for s in pl])
    dub, lek = re.search(r'dub(bing|bed)?(?![a-z])', tekst, re.I), re.search(r'lektor', tekst, re.I)
    if not pl and dzwiek and all(not jezyk(s['jezyk']) for s in dzwiek) and re.search(r'(?<![a-z])pl[ ._-]?dub|dubbing[ ._-]?pl|lektor[ ._-]?pl', nazwa, re.I):
        pl = dzwiek
    o['polski'] = '' if not pl else 'dubbing i lektor' if dub and lek else 'dubbing' if dub else 'lektor' if lek else 'tak'
    np = [s for s in napisy if jezyk(s['jezyk']) == 'pl']
    pelne = [s for s in np if not s['wymuszone'] and not re.search(r'forced|wymuszon', s['tytul'] or '', re.I)]
    o['napisy'] = 'tak' if pelne else 'tylko do obcych kwestii' if np else ''
    return o


def zbadaj(p):
    """Dla pliku, ktorego Jellyfin jeszcze nie zna."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-of', 'json', '-show_streams', '-show_format', p], capture_output=True, timeout=40, stdin=subprocess.DEVNULL)
    d, w = json.loads(r.stdout or b'{}'), []
    for s in d.get('streams', []):
        t = {'video': 'v', 'audio': 'a', 'subtitle': 's'}.get(s.get('codec_type'))
        if not t or (s.get('disposition') or {}).get('attached_pic'):
            continue
        tagi = {k.lower(): x for k, x in (s.get('tags') or {}).items()}
        w.append({'typ': t, 'kodek': s.get('codec_name'), 'jezyk': tagi.get('language'), 'tytul': tagi.get('title'), 'w': s.get('width'),
                  'h': s.get('height'), 'kanaly': s.get('channels'), 'kolor': s.get('color_transfer'),
                  'dv': any('dv_profile' in x for x in s.get('side_data_list') or []),
                  'wymuszone': (s.get('disposition') or {}).get('forced')})
    return dict(opisz(w, os.path.basename(p)), minuty=round(float(d.get('format', {}).get('duration') or 0) / 60))


# ---------- Jellyfin ----------
def z_jellyfin():
    """Filmy z bazy Jellyfin: {sciezka na dysku: opis} i {(nazwa pliku, rozmiar): opis} po zmianie folderu."""
    po_sciezce, po_pliku = {}, {}
    try:
        b = sqlite.do_odczytu(BAZA)
    except sqlite3.Error:
        return po_sciezce, po_pliku
    try:
        obraz = dict(b.execute('SELECT ItemId, Path FROM BaseItemImageInfos WHERE ImageType = 0').fetchall())
        tmdb = dict(b.execute("SELECT ItemId, ProviderValue FROM BaseItemProviders WHERE ProviderId = 'Tmdb'").fetchall())
        strumienie = {}
        for s in b.execute('SELECT * FROM MediaStreamInfos ORDER BY StreamIndex'):
            t = {0: 'a', 1: 'v', 2: 's'}.get(s['StreamType'])
            if t:
                strumienie.setdefault(s['ItemId'], []).append({
                    'typ': t, 'kodek': s['Codec'], 'jezyk': s['Language'], 'tytul': s['Title'], 'w': s['Width'], 'h': s['Height'],
                    'kanaly': s['Channels'], 'kolor': s['ColorTransfer'], 'dv': bool(s['DvProfile']), 'wymuszone': s['IsForced']})
        for r in b.execute("SELECT * FROM BaseItems WHERE Type LIKE '%.Movies.Movie' AND Path LIKE '/media/%'"):
            p = codziennie.DYSK + r['Path'][len('/media'):]
            o = {'id': r['Id'].replace('-', '').lower(), 'tytul': r['Name'], 'rok': r['ProductionYear'], 'tmdb': tmdb.get(r['Id']),
                 'oryginal': r['OriginalTitle'] or '', 'gatunki': [g for g in (r['Genres'] or '').split('|') if g],
                 'ocena': round(r['CommunityRating'], 1) if r['CommunityRating'] else None, 'krytycy': round(r['CriticRating']) if r['CriticRating'] is not None else None,
                 'minuty': round((r['RunTimeTicks'] or 0) / 6e8), 'plakat': obraz.get(r['Id'])}
            if strumienie.get(r['Id']):
                o['plik'] = opisz(strumienie[r['Id']], os.path.basename(p))
            po_sciezce[p] = po_pliku[os.path.basename(p), r['Size']] = o
    except sqlite3.Error as e:
        raise Blad('Nie udało się odczytać biblioteki Jellyfin (%s).' % e)
    finally:
        b.close()
    return po_sciezce, po_pliku


# ---------- skan ----------
def norma(tytul, rok):
    t = unicodedata.normalize('NFKD', tytul.lower().replace('ł', 'l'))
    return 'n:%s:%s' % (re.sub(r'[^a-z0-9]', '', t), rok)


def seriale_jellyfin():
    """{sciezka serialu na dysku: opis}"""
    try:
        b = sqlite.do_odczytu(BAZA)
    except sqlite3.Error:
        return {}
    try:
        obraz = dict(b.execute('SELECT ItemId, Path FROM BaseItemImageInfos WHERE ImageType = 0').fetchall())
        return {codziennie.DYSK + r['Path'][len('/media'):]: {
            'id': r['Id'].replace('-', '').lower() if obraz.get(r['Id']) else None, 'tytul': (r['Name'] or '').removesuffix(' (%s)' % r['ProductionYear']),
            'rok': r['ProductionYear'], 'oryginal': r['OriginalTitle'] or '', 'gatunki': [g for g in (r['Genres'] or '').split('|') if g],
            'ocena': round(r['CommunityRating'], 1) if r['CommunityRating'] else None, 'krytycy': round(r['CriticRating']) if r['CriticRating'] is not None else None}
            for r in b.execute("SELECT * FROM BaseItems WHERE Type LIKE '%.TV.Series' AND Path LIKE '/media/%'")}
    except sqlite3.Error as e:
        raise Blad('Nie udało się odczytać biblioteki Jellyfin (%s).' % e)
    finally:
        b.close()


def zbierz_seriale(pomin, stare=()):
    """Foldery tagow, ktorych nie ma w filmach: jedna pozycja na folder serialu. Obraz i dzwiek opisuje pierwszy odcinek."""
    znane, wynik = seriale_jellyfin(), []
    zbadane = {(s['sciezka'], s['pierwszy']): s['wlasne'] for s in stare if s.get('wlasne')}
    korzenie = {t['cel'] for t in jsony.wczytaj(codziennie.TAGI).values()}
    for f in sorted(korzenie - set(pomin)):
        d = os.path.join(codziennie.DYSK, f)
        for n, p in codziennie.pozycje(d) if os.path.isdir(d) else ():
            if os.path.relpath(p, codziennie.DYSK) in korzenie:
                continue
            try:
                pliki = [(x, os.stat(x)) for x in wideo(p)]
                ino = str(os.lstat(p).st_ino)
            except OSError:
                continue
            if not pliki:
                continue
            x, st = pliki[0]
            sciezka = os.path.relpath(x, codziennie.DYSK)
            wlasne = zbadane.get((sciezka, st.st_size))
            if not wlasne:
                try:
                    wlasne = zbadaj(x)
                except (OSError, ValueError, subprocess.SubprocessError):
                    wlasne = None
            r = nazwij.rozpoznaj(n)
            j = znane.get(p) or next((o for s, o in znane.items() if s.startswith(p + '/')), {})
            wynik.append({**opisz([], n), **(wlasne or {}), 'nr': ino, 'serial': True, 'sezon': r['sezon'], 'odcinki': len(pliki), 'folder': f, 'nazwa': n, 'plik': n,
                          'sciezka': sciezka, 'pierwszy': st.st_size, 'rozmiar': sum(q.st_size for _, q in pliki),
                          'od': time.strftime('%F', time.localtime(max(q.st_mtime for _, q in pliki))), 'tytul': j.get('tytul') or r['tytul'], 'rok': j.get('rok') or r['rok'],
                          'oryginal': j.get('oryginal', ''), 'gatunki': j.get('gatunki', []), 'ocena': j.get('ocena'), 'krytycy': j.get('krytycy'), 'id': j.get('id'), 'wlasne': wlasne})
    return wynik


def foldery_filmow(po_sciezce):
    return {t['cel'] for t in jsony.wczytaj(codziennie.TAGI).values()
            if t['nazwy'] or any(p.startswith(os.path.join(codziennie.DYSK, t['cel'], '')) for p in po_sciezce)}


def zbierz(stare=()):
    po_sciezce, po_pliku = z_jellyfin()
    zbadane = {(f['sciezka'], f['rozmiar']): f['wlasne'] for f in stare if f.get('wlasne')}
    korzenie = foldery_filmow(po_sciezce)
    filmy = []
    for f in sorted(korzenie):
        d = os.path.join(codziennie.DYSK, f)
        if not os.path.isdir(d):
            continue
        for n, p in codziennie.pozycje(d):
            try:
                pliki = [(x, os.stat(x)) for x in wideo(p)]
            except OSError:
                continue
            for x, st in pliki:
                sciezka, nazwa = os.path.relpath(x, codziennie.DYSK), os.path.basename(x)
                j = po_sciezce.get(x) or po_pliku.get((nazwa, st.st_size)) or {}
                m = re.fullmatch(r'(.+) \(((?:19|20)\d\d)\)', n) if len(pliki) == 1 else None
                tytul, rok = j.get('tytul') or (m[1] if m else os.path.splitext(nazwa)[0]), j.get('rok') or (int(m[2]) if m else None)
                wlasne = None
                if not j.get('plik'):
                    wlasne = zbadane.get((sciezka, st.st_size))
                    if not wlasne:
                        try:
                            wlasne = zbadaj(x)
                        except (OSError, ValueError, subprocess.SubprocessError):
                            wlasne = None
                klucze = {'t:' + j['tmdb']} if j.get('tmdb') else set()
                if rok:
                    klucze.add(norma(tytul, rok))
                if m:
                    klucze.add(norma(m[1], int(m[2])))
                filmy.append({**(j.get('plik') or wlasne or opisz([], nazwa)), 'nr': str(st.st_ino), 'folder': f, 'nazwa': n, 'plik': nazwa,
                              'sciezka': sciezka, 'rozmiar': st.st_size, 'od': time.strftime('%F', time.localtime(st.st_mtime)),
                              'tytul': tytul, 'rok': rok, 'oryginal': j.get('oryginal', ''), 'gatunki': j.get('gatunki', []), 'ocena': j.get('ocena'), 'krytycy': j.get('krytycy'),
                              'minuty': j.get('minuty') or (wlasne or {}).get('minuty') or 0, 'id': j.get('id') if j.get('plakat') else None,
                              'plakat': j.get('plakat'), 'wlasne': wlasne, 'klucze': sorted(klucze)})
    return filmy, korzenie


def grupy(filmy):
    """Kopie tego samego filmu: ten sam numer TMDB albo ten sam tytul i rok."""
    wynik = []
    for f in filmy:
        k, g = set(f['klucze']), [f['nr']]
        for stara in [x for x in wynik if x[0] & k]:
            wynik.remove(stara)
            k, g = k | stara[0], stara[1] + g
        wynik.append((k, g))
    return [g for _, g in wynik if len(g) > 1]


def znak(g):
    return '|'.join(sorted(g))


def skan(rodzaj=None):
    """rodzaj: opis do dziennika albo None, gdy strona tylko odswieza widok."""
    with blok:
        if not codziennie.dysk_jest():
            raise Blad('Dysk nie jest podłączony.')
        stare = jsony.wczytaj(PLIK, {})
        filmy, korzenie = zbierz(stare.get('filmy', []))
        d = {'czas': time.time(), 'filmy': filmy, 'duplikaty': grupy(filmy), 'seriale': zbierz_seriale(korzenie, stare.get('seriale', []))}
        jsony.zapisz(PLIK, d)
    if rodzaj:
        po = {f['nr']: f for f in filmy}
        widoczne = [g for g in d['duplikaty'] if znak(g) not in ukryte()]
        codziennie.log('SKAN DUPLIKATÓW %s: filmów %d, w kilku kopiach %d' % (rodzaj, len(filmy), len(widoczne)))
        for g in widoczne:
            codziennie.log('DUPLIKAT %s: %s' % (po[g[0]]['tytul'], ' oraz '.join('%s/%s' % (po[n]['folder'], po[n]['nazwa']) for n in g)))
    return d


def ukryte():
    return jsony.wczytaj(UKRYTE, [])


def ile():
    """Liczba duplikatow z ostatniego skanu, bez czytania dysku."""
    try:
        u = ukryte()
        return sum(znak(g) not in u for g in jsony.wczytaj(PLIK, {}).get('duplikaty', []))
    except ValueError:
        return 0


def dla_strony(d):
    u, zbedne = ukryte(), ('wlasne', 'klucze', 'plakat', 'sciezka', 'pierwszy')
    return {'czas': d['czas'], 'filmy': [{k: v for k, v in f.items() if k not in zbedne} for f in d['filmy']],
            'seriale': [{k: v for k, v in f.items() if k not in zbedne} for f in d.get('seriale', [])],
            'foldery': sorted({t['cel'] for t in jsony.wczytaj(codziennie.TAGI, {}).values()}),
            'duplikaty': [{'kopie': g, 'ukryty': znak(g) in u} for g in d['duplikaty']]}


def stan():
    d = jsony.wczytaj(PLIK, {})
    czas = d.get('czas', 0)
    if czas <= zmiana or not 0 <= time.time() - czas < SWIEZE:
        d = skan()
    return dla_strony(d)


def niewazne():
    """Panel zmienil cos na dysku, wiec strona ma dostac swiezy wynik."""
    global zmiana
    zmiana = time.time()


def skanuj(d):
    n = skan('ręczny')
    ile_d = ile()
    return 'Sprawdzono filmy: %d, seriale: %d. %s' % (len(n['filmy']), len(n['seriale']), 'W kilku kopiach: %d.' % ile_d if ile_d else 'Nie ma duplikatów.')


def ukryj(d):
    z = znak([str(x) for x in d.get('kopie') or []])
    with blok:
        obecne = [znak(g) for g in jsony.wczytaj(PLIK, {}).get('duplikaty', [])]
        if z not in obecne:
            raise Blad('Ta lista się zmieniła. Odśwież stronę.')
        u = [x for x in ukryte() if x != z and x in obecne]
        if d.get('ukryj') is True:
            u.append(z)
        jsony.zapisz(UKRYTE, u)
    return 'Ukryto. Film wróci na listę, jeśli pojawi się kolejna kopia.' if d.get('ukryj') is True else 'Film wrócił na listę duplikatów.'


# ---------- usuwanie kopii ----------
def do_usuniecia(f):
    """(sciezka pozycji, lista plikow do usuniecia, czy znika caly folder)."""
    katalog = os.path.join(codziennie.DYSK, f['folder'])
    p, x = os.path.join(katalog, f['nazwa']), os.path.join(codziennie.DYSK, f['sciezka'])
    if (f['nazwa'] not in [n for n, _ in codziennie.pozycje(katalog)] or os.path.realpath(x) != os.path.join(os.path.realpath(codziennie.DYSK), f['sciezka'])
            or not os.path.isfile(x) or str(os.stat(x).st_ino) != f['nr']):
        raise Blad('Ta kopia zmieniła się na dysku. Odśwież stronę.')
    if os.path.isdir(p) and wideo(p) == [x]:
        return p, [os.path.join(g, n) for g, _, pliki in os.walk(p) for n in pliki], True
    # w folderze sa inne filmy albo plik lezy luzem: znika tylko ten film i jego napisy, plakaty, opisy
    d, rdzen = os.path.dirname(x), os.path.splitext(os.path.basename(x))[0]
    inne = [os.path.splitext(n)[0] for n in os.listdir(d) if FILM.search(n) and n != os.path.basename(x)]
    dluzsze = tuple(r for r in inne if r.startswith(rdzen))
    wynik = [x]
    for n in sorted(os.listdir(d)):
        if (os.path.isfile(os.path.join(d, n)) and not FILM.search(n) and not n.startswith(dluzsze)
                and re.fullmatch(re.escape(rdzen) + r'(\..+|-\w+\.(jpg|jpeg|png|webp|nfo))', n, re.I)):
            wynik.append(os.path.join(d, n))
    return p, wynik, False


def usun(d):
    """Bez "tak" tylko opisuje, co zniknie. Nigdy nie usuwa ostatniej kopii."""
    nr = str(d.get('nr') or '')
    try:
        with codziennie.blokada(czekaj=False):
            stan_teraz = skan()
            po = {f['nr']: f for f in stan_teraz['filmy']}
            g = next((g for g in stan_teraz['duplikaty'] if nr in g), None)
            if not g:
                raise Blad('Ten film nie ma już drugiej kopii, więc nie można go tu usunąć. Odśwież stronę.')
            f = po[nr]
            p, pliki, caly = do_usuniecia(f)
            zostaja = []
            for n in g:
                x = os.path.join(codziennie.DYSK, po[n]['sciezka'])
                if n != nr and x not in pliki and os.path.isfile(x) and os.path.getsize(x) == po[n]['rozmiar'] > 0:
                    zostaja.append(po[n])
            if not zostaja:
                raise Blad('Nie znaleziono drugiej kopii na dysku. Niczego nie usunięto.')
            if time.time() - codziennie.ostatnia_zmiana(p if caly else pliki[0]) < 60:
                raise Blad('Ta kopia zmieniła się przed chwilą, może się jeszcze kopiować. Spróbuj za minutę.')
            bajty = sum(os.lstat(x).st_size for x in pliki)
            if d.get('tak') is not True:
                return {'co': os.path.relpath(p if caly else pliki[0], codziennie.DYSK), 'folder': caly, 'plikow': len(pliki), 'rozmiar': bajty,
                        'zostaja': [{'nazwa': z['sciezka'], 'jakosc': z['jakosc']} for z in zostaja]}
            co = os.path.relpath(p if caly else pliki[0], codziennie.DYSK)
            ino = str(os.lstat(p).st_ino)
            try:
                if caly:
                    shutil.rmtree(p)
                else:
                    for x in pliki:
                        os.remove(x)
            except OSError as e:
                codziennie.log('BLAD usuwania kopii %s: %s' % (co, e.strerror))
                raise Blad('Nie udało się usunąć wszystkich plików tej kopii: %s.' % e.strerror)
            finally:
                niewazne()
            codziennie.log('USUNIĘTO KOPIĘ %s: %s (%.1f GB). Została: %s' % (f['tytul'], co, bajty / 1e9, ', '.join(z['sciezka'] for z in zostaja)))
            if not os.path.lexists(p):  # numer i-wezla moze dostac nowy film
                s = jsony.wczytaj(codziennie.STAN, {})
                if s.pop(ino, None) is not None:
                    jsony.zapisz(codziennie.STAN, s)
            return 'Usunięto kopię. Zwolniono %s GB.' % ('%.1f' % (bajty / 1e9)).replace('.', ',')
    except BlockingIOError:
        raise Blad('Trwa sprawdzanie nazw. Spróbuj, gdy się skończy.')


# Explicit library deletion, separate from duplicate cleanup.
import hashlib, hmac, secrets
_LIBRARY_DELETE_KEY = secrets.token_bytes(32)

def usun_film(d):
    nr, folder, nazwa = (str(d.get(k) or '') for k in ('nr','folder','nazwa'))
    if not nr or not folder or not nazwa:
        raise Blad('Brak identyfikatora filmu.')
    try:
        with codziennie.blokada(czekaj=False):
            matches = [f for f in skan()['filmy'] if str(f['nr']) == nr and f['folder'] == folder and f['nazwa'] == nazwa]
            if len(matches) != 1:
                raise Blad('Film zmienił się na dysku. Odśwież bibliotekę.')
            f = matches[0]
            p, pliki, caly = do_usuniecia(f)
            root = os.path.realpath(codziennie.DYSK)
            real = os.path.realpath(p)
            expected = os.path.join(root, folder, nazwa)
            if not caly or not os.path.isdir(p):
                raise Blad('Film nie ma osobnego folderu lub folder zawiera inne filmy. Niczego nie usunięto.')
            if real != expected or real == root or os.path.commonpath([root, real]) != root or os.path.islink(p) or os.path.ismount(p):
                raise Blad('Niebezpieczna ścieżka. Niczego nie usunięto.')
            st = os.lstat(p)
            for base, dirs, files in os.walk(p, followlinks=False):
                for name in dirs:
                    q = os.path.join(base, name)
                    if not os.path.islink(q) and (os.path.ismount(q) or os.lstat(q).st_dev != st.st_dev):
                        raise Blad('Folder zawiera inny dysk. Niczego nie usunięto.')
            rel = os.path.relpath(real,root)
            expiry = int(time.time()) + 300
            def sign(t):
                msg = json.dumps([nr, rel, st.st_dev, st.st_ino, st.st_mtime_ns, t],ensure_ascii=False).encode()
                return hmac.new(_LIBRARY_DELETE_KEY,msg,hashlib.sha256).hexdigest()
            token = d.get('token')
            if not token:
                return {'folder':rel,'token':str(expiry)+'.'+sign(expiry),'title':f['tytul']}
            try:
                stamp, signature = str(token).split('.',1)
                stamp=int(stamp)
            except (ValueError,TypeError):
                raise Blad('Potwierdzenie jest nieprawidłowe.')
            if not time.time() <= stamp <= time.time()+300 or not hmac.compare_digest(signature,sign(stamp)):
                raise Blad('Potwierdzenie wygasło lub folder się zmienił. Spróbuj ponownie.')
            try:
                shutil.rmtree(p)
            except OSError as e:
                raise Blad('Usuwanie nie powiodło się w całości: '+str(e))
            finally:
                niewazne()
            codziennie.log('USUNIĘTO FILM Z BIBLIOTEKI: '+rel)
            return {'removed':True,'folder':rel}
    except BlockingIOError:
        raise Blad('Dysk jest zajęty. Spróbuj ponownie.')

# ---------- plakaty ----------
def plakat(ident):
    """Zmniejszony plakat (JPEG). ident pochodzi z adresu, wiec musi byc na liscie filmow."""
    f = next((f for f in jsony.wczytaj(PLIK, {}).get('filmy', []) if f['id'] and f['id'] == ident), None)
    if not f:
        f = historia.z_plakatem(ident)
        stary = None if f else historia.stary_plakat(ident)
        if stary:
            return stary
    if not f:
        raise Blad('Nie ma takiego plakatu.')
    for poczatek, katalog in (('/config/', JELLYFIN), ('/media/', codziennie.DYSK)):
        if f['plakat'].startswith(poczatek):
            p = os.path.realpath(os.path.join(katalog, f['plakat'][len(poczatek):]))
            if p.startswith(os.path.realpath(katalog) + os.sep):
                break
    else:
        raise Blad('Nie ma takiego plakatu.')
    try:
        maly = os.path.join(PLAKATY, '%s-%d.jpg' % (ident, os.stat(p).st_mtime))
        with contextlib.suppress(FileNotFoundError):
            with open(maly, 'rb') as g:
                return g.read()
        from PIL import Image
        with obrazy:  # po jednym, zeby nie zajac calej pamieci
            with Image.open(p) as o:
                o.draft('RGB', (600, 900))
                o = o.convert('RGB')
                o.thumbnail((300, 450))
                b = io.BytesIO()
                o.save(b, 'JPEG', quality=82)
        os.makedirs(PLAKATY, exist_ok=True)
        tmp = '%s.%d' % (maly, threading.get_ident())
        with open(tmp, 'wb') as g:
            g.write(b.getvalue())
        os.replace(tmp, maly)
        return b.getvalue()
    except (OSError, ValueError):
        raise Blad('Nie udało się odczytać plakatu.')
