"""Jellyfin w panelu: szczegoly filmu, ulubione, wznawianie i odtwarzanie. Obraz i dzwiek przygotowuje Jellyfin.

Polaczenie przez Quick Connect (kod zatwierdzany w Jellyfinie), wiec panel nie zna hasla. Token jest tylko na
serwerze: przegladarka telewizora dostaje strumien przez panel i nigdy nie widzi klucza. Telefon i komputer nie odtwarzaja filmow. Plik tokenu nie trafia do kopii panelu.
"""
import http.client, json, os, re, threading, time, urllib.parse
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.integrations import jellyfin
from bakaj.integrations.jellyfin import ID, api, ident, konto, nr_sciezki, pozycja, sekundy, widz

_wzor = lambda *w: re.compile('|'.join(w).replace('%s', ID), re.I)
FILM = _wzor(r'videos/%s/(?:master|main)\.m3u8', r'videos/%s/hls1/[\w-]+/-?\d+\.(?:ts|mp4|m4s)', r'videos/%s/stream(?:\.\w{1,8})?',
             r'videos/%s/%s/subtitles/\d+/(?:\d+/)?stream\.vtt')  # tylko telewizor
GRAFIKA = _wzor(r'userimage', r'items/%s/images/(?:primary|backdrop|logo|thumb)(?:/\d+)?')
KLUCZ = re.compile(r'([?&])(?:apikey|api_key)=[^&\s"]*&?', re.I)
blokada = threading.Lock()
kod_qc = {}
SESJE = os.path.join(DANE, 'jf-sesje.stan')
czynne = {}  # {sesja przeliczania: czas ostatniego znaku zycia od odtwarzacza}


# ---------- polaczenie ----------
def stan(d):
    k = jellyfin.zapisane()
    if not k.get('token'):
        return {'polaczony': False}
    try:
        return {'polaczony': True, 'konto': api('GET', '/Users/Me', timeout=8).get('Name', '')}
    except Blad as e:
        if 'Połącz' in str(e):
            return {'polaczony': False}
        raise


def polacz(d):
    r = api('POST', '/QuickConnect/Initiate')
    kod_qc.clear()
    kod_qc.update(sekret=r['Secret'], czas=time.time())
    return {'kod': r['Code']}


def polacz_stan(d):
    s = kod_qc.get('sekret')
    if not s:
        return {'polaczony': bool(jellyfin.zapisane().get('token')), 'wygasl': True}
    try:
        gotowe = api('GET', '/QuickConnect/Connect', secret=s).get('Authenticated')
    except Blad as e:
        if 'nie ma dostępu' in str(e):
            kod_qc.clear()
            return {'polaczony': False, 'wygasl': True}
        raise
    if not gotowe:
        return {'polaczony': False}
    r = api('POST', '/Users/AuthenticateWithQuickConnect', {'Secret': s})
    kod_qc.clear()
    jellyfin.zapamietaj(r['AccessToken'], r['User']['Id'])
    return {'polaczony': True, 'konto': r['User'].get('Name', '')}


# ---------- szczegoly ----------
def _sciezki(z, typ):
    return [{'nr': s['Index'], 'nazwa': s.get('DisplayTitle') or s.get('Title') or s.get('Codec', ''), 'jezyk': s.get('Language') or '',
             'obraz': typ == 'Subtitle' and not s.get('IsTextSubtitleStream')} for s in z.get('MediaStreams') or [] if s.get('Type') == typ]


def _krotko(x):
    return {'id': x['Id'].replace('-', ''), 'typ': x.get('Type'), 'tytul': x.get('Name', ''), 'rok': x.get('ProductionYear'), 'dlugosc': sekundy(x.get('RunTimeTicks')),
            'sezon': x.get('ParentIndexNumber'), 'odcinek': x.get('IndexNumber'), 'opis': x.get('Overview') or '',
            'obraz': bool((x.get('ImageTags') or {}).get('Primary')), **widz(x)}


def film(d):
    x = api('GET', '/Items/' + ident(d), userId=konto())
    ludzie = x.get('People') or []
    kto = lambda *t: [p['Name'] for p in ludzie if p.get('Type') in t][:4]
    zw = [m[1] for t in x.get('RemoteTrailers') or [] for m in [re.search(r'(?:v=|youtu\.be/|embed/)([\w-]{11})', t.get('Url') or '')] if m]
    w = {**_krotko(x), 'oryginal': x.get('OriginalTitle') or '', 'wiek': x.get('OfficialRating') or '',
         'ocena': round(x['CommunityRating'], 1) if x.get('CommunityRating') else None,
         'krytycy': round(x['CriticRating']) if x.get('CriticRating') is not None else None,
         'gatunki': x.get('Genres') or [], 'haslo': (x.get('Taglines') or [''])[0], 'rezyseria': kto('Director'), 'scenariusz': kto('Writer'),
         'studia': [s['Name'] for s in x.get('Studios') or []][:3], 'zwiastun': zw[0] if zw else '',
         'obsada': [{'imie': p['Name'], 'rola': p.get('Role') or '', 'foto': p['Id'].replace('-', '') if p.get('PrimaryImageTag') else ''}
                    for p in ludzie if p.get('Type') in ('Actor', 'GuestStar')][:16],
         'tlo': bool(x.get('BackdropImageTags')), 'serial': x.get('SeriesName') or '', 'serial_id': (x.get('SeriesId') or '').replace('-', '')}
    if w['typ'] == 'Series':
        w['odcinki'] = [_krotko(o) for o in api('GET', '/Shows/%s/Episodes' % w['id'], userId=konto(), fields='Overview', isMissing='false').get('Items', [])]
        n = api('GET', '/Shows/NextUp', userId=konto(), seriesId=w['id'], limit=1).get('Items', [])
        trwa = [o for o in w['odcinki'] if o['pozycja']]
        w['nastepny'] = trwa[0]['id'] if trwa else n[0]['Id'].replace('-', '') if n else w['odcinki'][0]['id'] if w['odcinki'] else ''
    else:
        w['wersje'] = [{'id': z['Id'], 'nazwa': z.get('Name') or '', 'plik': (z.get('Container') or '').upper(), 'rozmiar': z.get('Size') or 0,
                        'wideo': ', '.join(s['nazwa'] for s in _sciezki(z, 'Video')[:1]), 'audio': _sciezki(z, 'Audio'), 'napisy': _sciezki(z, 'Subtitle'),
                        'ciezki': any(s.get('Type') == 'Video' and (s.get('Width') or 0) > 2000 for s in z.get('MediaStreams') or []),
                        'audio_nr': z.get('DefaultAudioStreamIndex'), 'napisy_nr': z.get('DefaultSubtitleStreamIndex')} for z in x.get('MediaSources') or []]
    return w


def podobne(d):
    return [_krotko(x) for x in api('GET', '/Items/%s/Similar' % ident(d), userId=konto(), limit=12).get('Items', [])]


def moje(d):
    """Ulubione i zaczete tytuly dla biblioteki; zaczety odcinek wskazuje na swoj serial."""
    k = konto()
    u = api('GET', '/Items', userId=k, recursive='true', filters='IsFavorite', includeItemTypes='Movie,Series', limit=500).get('Items', [])
    t = api('GET', '/UserItems/Resume', userId=k, mediaTypes='Video', limit=60).get('Items', [])
    return {'ulubione': [x['Id'].replace('-', '') for x in u], 'trwa': list(dict.fromkeys((x.get('SeriesId') or x['Id']).replace('-', '') for x in t))}


def ulubiony(d):
    return widz({'UserData': api('POST' if d.get('tak') is True else 'DELETE', '/UserFavoriteItems/' + ident(d), userId=konto())})


def obejrzany(d):
    return widz({'UserData': api('POST' if d.get('tak') is True else 'DELETE', '/UserPlayedItems/' + ident(d), userId=konto())})


# ---------- odtwarzanie ----------
def _profil(maks):
    """Co odtworzy przegladarka bez przeliczania. Reszte przelicza Jellyfin: obraz do H.264 (najwyzej 1080p), dzwiek do AAC."""
    war = lambda w, p, v, wym=False: {'Condition': w, 'Property': p, 'Value': v, 'IsRequired': wym}
    hls = {'Type': 'Video', 'Context': 'Streaming', 'Protocol': 'hls', 'MaxAudioChannels': '2', 'MinSegments': 1, 'BreakOnNonKeyFrames': False,
           'AudioCodec': 'aac'}
    return {
        'Name': 'BAKAJ', 'MaxStreamingBitrate': maks, 'MaxStaticBitrate': maks,
        'DirectPlayProfiles': [{'Type': 'Video', 'Container': 'mp4,m4v', 'VideoCodec': 'h264', 'AudioCodec': 'aac,mp3,opus,flac'}],
        'TranscodingProfiles': [{**hls, 'Container': 'ts', 'VideoCodec': 'h264'}],
        'CodecProfiles': [
            {'Type': 'Video', 'Codec': 'h264', 'Conditions': [war('NotEquals', 'IsAnamorphic', 'true'), war('LessThanEqual', 'VideoLevel', '52'),
                                                             war('EqualsAny', 'VideoProfile', 'high|main|baseline|constrained baseline'),
                                                             war('LessThanEqual', 'Width', '1920')]},
            {'Type': 'VideoAudio', 'Conditions': [war('Equals', 'IsSecondaryAudio', 'false')]}],
        'SubtitleProfiles': [{'Format': 'vtt', 'Method': 'External'}] + [{'Format': f, 'Method': 'Encode'} for f in ('pgssub', 'dvdsub', 'dvbsub', 'pgs')]}


def _przez_panel(u):
    return '/api/jf-v' + KLUCZ.sub(r'\1', u)


def odtworz(d):
    i, kto = ident(d), konto()
    maks = d.get('jakosc') or 120_000_000
    if type(maks) is not int or not 300_000 <= maks <= 200_000_000:
        raise Blad('Nieprawidłowe dane.')
    r = api('POST', '/Items/%s/PlaybackInfo' % i, {
        'UserId': kto, 'MediaSourceId': ident(d, 'wersja') if d.get('wersja') else None, 'StartTimeTicks': pozycja(d), 'AudioStreamIndex': nr_sciezki(d, 'audio'),
        'SubtitleStreamIndex': nr_sciezki(d, 'napisy'), 'MaxStreamingBitrate': maks, 'EnableDirectPlay': True, 'EnableDirectStream': True, 'EnableTranscoding': True,
        'AllowVideoStreamCopy': True, 'AllowAudioStreamCopy': True, 'AutoOpenLiveStream': True, 'DeviceProfile': _profil(maks)}, timeout=60)
    if r.get('ErrorCode') or not r.get('MediaSources'):
        raise Blad('Jellyfin nie może odtworzyć tego pliku.')
    z = next((z for z in r['MediaSources'] if d.get('wersja') and z['Id'].replace('-', '') == ident(d, 'wersja')), r['MediaSources'][0])
    w = next((s for s in z.get('MediaStreams') or [] if s.get('Type') == 'Video'), {})
    if not d.get('jakosc') and (w.get('Width') or 0) > 2000 and not z.get('SupportsDirectPlay'):
        return odtworz({**d, 'jakosc': 4_000_000})  # 4K przekracza moc Raspberry Pi 5 (ok. 0,4 predkosci); 720p tylko zmniejsza obciazenie
    sesja = r.get('PlaySessionId') or ''
    if z.get('SupportsDirectPlay'):
        metoda, url = 'DirectPlay', '/Videos/%s/stream.%s?%s' % (i, re.sub(r'\W.*', '', z.get('Container') or 'mp4'), urllib.parse.urlencode(
            {'Static': 'true', 'mediaSourceId': z['Id'], 'playSessionId': sesja, 'deviceId': jellyfin.urzadzenie()['urzadzenie']}))
    elif z.get('TranscodingUrl'):
        metoda, url = 'Transcode', z['TranscodingUrl']
        with blokada:
            czynne[sesja] = time.time()
            _sesje_zapisz()
    else:
        raise Blad('Jellyfin nie może odtworzyć tego pliku.')
    a, n = z.get('DefaultAudioStreamIndex'), z.get('DefaultSubtitleStreamIndex')
    a, n = a if nr_sciezki(d, 'audio') is None else d['audio'], n if nr_sciezki(d, 'napisy') is None else d['napisy']
    tekst = next((s['DeliveryUrl'] for s in z.get('MediaStreams') or [] if s.get('Type') == 'Subtitle' and s['Index'] == n
                  and s.get('DeliveryMethod') == 'External' and s.get('DeliveryUrl')), None)
    return {'url': _przez_panel(url), 'hls': '.m3u8' in url.lower(), 'metoda': metoda, 'sesja': sesja, 'wersja': z['Id'], 'dlugosc': sekundy(z.get('RunTimeTicks')),
            'audio': a, 'napisy': -1 if n is None else n, 'napisy_url': _przez_panel(tekst) if tekst else '', 'powody': z.get('TranscodingReasons') or [],
            'sciezki_audio': _sciezki(z, 'Audio'), 'sciezki_napisy': _sciezki(z, 'Subtitle')}


def _sesje_zapisz():
    try:
        with open(SESJE, 'w', encoding='utf-8') as f:
            json.dump(czynne, f)
    except OSError:
        pass


def _zakoncz_przeliczanie(sesja):
    with blokada:
        if czynne.pop(sesja, None) is not None:
            _sesje_zapisz()
    try:
        api('DELETE', '/Videos/ActiveEncodings', deviceId=jellyfin.urzadzenie()['urzadzenie'], playSessionId=sesja)
    except Blad:
        pass


def petla():
    """Konczy przeliczanie filmow porzuconych bez pozegnania (zanik sieci, zamknieta przegladarka, restart panelu)."""
    try:
        with open(SESJE, encoding='utf-8') as f:
            czynne.update({str(k): float(v) for k, v in json.load(f).items()})
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    while True:
        time.sleep(20)
        for s in [s for s, t in list(czynne.items()) if time.time() - t > 150]:
            _zakoncz_przeliczanie(s)


def postep(d):
    """Pozycja filmu dla Jellyfina: stad bierze sie wznawianie i oznaczenie obejrzanych."""
    z, sesja = d.get('zdarzenie'), str(d.get('sesja', ''))
    if z not in ('start', 'trwa', 'stop') or not re.fullmatch(r'[\w-]{0,64}', sesja):
        raise Blad('Nieprawidłowe dane.')
    if z == 'trwa' and sesja in czynne:
        czynne[sesja] = time.time()
    b = {'ItemId': ident(d), 'MediaSourceId': ident(d, 'wersja'), 'PlaySessionId': sesja, 'PositionTicks': pozycja(d)}
    if z != 'stop':
        b.update(IsPaused=d.get('pauza') is True, IsMuted=False, CanSeek=True, AudioStreamIndex=nr_sciezki(d, 'audio'), SubtitleStreamIndex=nr_sciezki(d, 'napisy'),
                 PlayMethod='DirectPlay' if d.get('metoda') == 'DirectPlay' else 'Transcode')
    api('POST', '/Sessions/Playing' + {'start': '', 'trwa': '/Progress', 'stop': '/Stopped'}[z], b)
    if z == 'stop' and d.get('metoda') != 'DirectPlay':
        _zakoncz_przeliczanie(sesja)
    return True


def sasiednie(d):
    """Poprzedni i nastepny odcinek serialu."""
    i = ident(d)
    l = [_krotko(o) for o in api('GET', '/Shows/%s/Episodes' % ident(d, 'serial'), userId=konto(), isMissing='false').get('Items', [])]
    k = next((n for n, o in enumerate(l) if o['id'] == i), None)
    return {'poprzedni': l[k - 1] if k else None, 'nastepny': l[k + 1] if k is not None and k + 1 < len(l) else None}


def strumien(h):
    """Przekazuje obraz, dzwiek, napisy i grafiki z Jellyfina. Tylko odczyt i tylko adresy z list FILM i GRAFIKA."""
    sciezka, _, pyt = h.path[len('/api/jf-v/'):].partition('?')
    if not GRAFIKA.fullmatch(sciezka):
        if not FILM.fullmatch(sciezka):
            return h.nie_ma()
        if not h.telewizor:
            return h.nie_tutaj()
    n = {'Authorization': jellyfin.naglowek()}
    n.update({k: h.headers[k] for k in ('Range', 'If-Range') if h.headers.get(k)})
    c = http.client.HTTPConnection(jellyfin.ADRES, jellyfin.PORT, timeout=90)
    try:
        try:
            c.request('GET', '/' + sciezka + ('?' + KLUCZ.sub(r'\1', '?' + pyt)[1:] if pyt else ''), headers=n)
            r = c.getresponse()
        except (OSError, http.client.HTTPException):
            return h.odpowiedz(502, {'blad': 'Jellyfin nie odpowiada.'})
        lista, tresc = sciezka.lower().endswith('.m3u8'), None
        if lista and r.status == 200:
            tresc = '\n'.join('/api/jf-v' + w if w.startswith('/') else w for w in KLUCZ.sub(r'\1', r.read().decode('utf-8')).split('\n')).encode()
        h.connection.settimeout(1800)  # przegladarka przestaje czytac, gdy ma zapas albo film stoi na pauzie
        h.send_response(r.status)
        for k in ('Content-Type', 'Content-Range', 'Accept-Ranges', 'Content-Length'):
            v = r.getheader(k)
            if v and not (tresc is not None and k == 'Content-Length'):
                h.send_header(k, v)
        if tresc is not None:
            h.send_header('Content-Length', str(len(tresc)))
        h.send_header('Cache-Control', 'private, max-age=86400' if '/images/' in sciezka.lower() and r.status == 200 else 'no-store')
        h.send_header('X-Content-Type-Options', 'nosniff')
        h.end_headers()
        if tresc is not None:
            h.wfile.write(tresc)
            return
        while True:
            b = r.read1(262144)
            if not b:
                break
            h.wfile.write(b)
    except (OSError, http.client.HTTPException):
        h.close_connection = True  # przerwane przez przegladarke albo Jellyfina; naglowki juz poszly
    finally:
        c.close()


GET = {}
POST = {'/api/jf-stan': stan, '/api/jf-polacz': polacz, '/api/jf-polacz-stan': polacz_stan, '/api/jf-film': film, '/api/jf-podobne': podobne, '/api/jf-moje': moje,
        '/api/jf-ulubiony': ulubiony, '/api/jf-obejrzany': obejrzany, '/api/jf-odtworz': odtworz, '/api/jf-postep': postep, '/api/jf-sasiednie': sasiednie}
