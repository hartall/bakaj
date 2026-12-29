"""Odtwarzanie na telewizorze podlaczonym do Raspberry Pi: mpv gra oryginalny plik z Jellyfina, bez przeliczania.

Panel uruchamia mpv na wierzchu przegladarki i pilnuje go przez gniazdo IPC. Przyciski na ekranie rysuje telewizor.lua.
Klucz Jellyfina idzie do mpv przez gniazdo, zeby nie bylo go widac na liscie procesow.
"""
import contextvars, glob, json, os, re, shutil, socket, subprocess, threading, time, urllib.parse
import ekran, jf
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.integrations import jellyfin

TU = os.path.dirname(os.path.abspath(__file__))
KAT = os.environ.get('XDG_RUNTIME_DIR') or '/run/user/%d' % os.getuid()
GNIAZDO = os.path.join(KAT, 'bakaj-mpv.sock')
USTAW = os.path.join(DANE, 'telewizor.stan')
OPCJE = ['--no-config', '--load-scripts=no', '--ytdl=no', '--no-terminal', '--idle=yes', '--force-window=yes', '--fs', '--no-input-default-bindings', '--osc=no',
         '--osd-level=0', '--osd-bar=no', '--cursor-autohide=always', '--wayland-app-id=bakaj-tv', '--title=BAKAJ', '--profile=fast', '--vo=gpu', '--gpu-api=opengl',
         '--hwdec=drm', '--tone-mapping=clip', '--gamut-mapping-mode=clip', '--fbo-format=rgba8', '--ao=alsa,pipewire', '--sub-font-size=40']
TEKSTY = {
    'pl': {'nap': 'Napisy', 'aud': 'Dźwięk', 'ust': 'Ustawienia', 'wyl': 'Wyłączone', 'ulub': 'Do ulubionych', 'ulub1': 'W ulubionych', 'pred': 'Prędkość', 'prop': 'Proporcje obrazu',
           'dop': 'Dopasuj', 'wyp': 'Wypełnij (przytnij)', 'roz': 'Rozciągnij', 'wyj': 'Wyjście dźwięku', 'oryg': 'Oryginalne (Dolby)', 'ster': 'Stereo', 'koniec': 'Koniec', 'wczyt': 'Wczytuję…'},
    'en': {'nap': 'Subtitles', 'aud': 'Audio', 'ust': 'Settings', 'wyl': 'Off', 'ulub': 'Add to favourites', 'ulub1': 'In favourites', 'pred': 'Speed', 'prop': 'Aspect ratio',
           'dop': 'Fit', 'wyp': 'Fill (crop)', 'roz': 'Stretch', 'wyj': 'Audio output', 'oryg': 'Original (Dolby)', 'ster': 'Stereo', 'koniec': 'Ends', 'wczyt': 'Loading…'}}
blokada = threading.Lock()
gra = None
wynik = {}  # czym skonczylo sie ostatnie odtwarzanie


def _hdmi(kat='/proc/asound'):
    """Karta dzwiekowa wlaczonego telewizora i formaty Dolby, ktore telewizor przyjmie bez rozkodowania."""
    for p in sorted(glob.glob(kat + '/card*/eld*')):
        try:
            with open(p) as f:
                t = f.read()
            with open(os.path.join(os.path.dirname(p), 'id')) as f:
                karta = f.read().strip()
        except OSError:
            continue
        if re.search(r'monitor_present\s+1', t) or 'sad0_coding_type' in t:
            typy = re.findall(r'coding_type\s+\[(0x\w+)\]', t)
            return karta, [n for k, n in (('0x2', 'ac3'), ('0xa', 'eac3'), ('0xc', 'truehd')) if k in typy]
    return None, []


def _wolna(karta, kat='/proc/asound', ile=10):
    """Czeka, az przegladarka zwolni dzwiek HDMI po animacji startowej (kilka sekund). Zajeta karta oznaczalaby film bez Dolby albo zawieszenie."""
    koniec = time.monotonic() + ile
    while time.monotonic() < koniec:
        try:
            with open('%s/%s/pcm0p/sub0/status' % (kat, karta)) as f:
                if f.read().startswith('closed'):
                    return True
        except OSError:
            return True
        time.sleep(.2)
    return False


def _ustawienia():
    try:
        with open(USTAW, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _plan(i, wersja=None, audio=None, napisy=None):
    """Wszystko, co mpv musi wiedziec o filmie: adres pliku, sciezki, tytul i sasiednie odcinki."""
    konto = jellyfin.konto()
    x = jellyfin.api('GET', '/Items/' + i, userId=konto)
    r = jellyfin.api('POST', '/Items/%s/PlaybackInfo' % i, {
        'UserId': konto, 'MediaSourceId': wersja, 'MaxStreamingBitrate': 10 ** 9, 'EnableDirectPlay': True, 'EnableDirectStream': True, 'EnableTranscoding': False,
        'DeviceProfile': {'Name': 'BAKAJ TV', 'MaxStreamingBitrate': 10 ** 9, 'MaxStaticBitrate': 10 ** 9, 'DirectPlayProfiles': [{'Type': 'Video'}],
                          'SubtitleProfiles': [{'Format': f, 'Method': m} for f in ('srt', 'subrip', 'ass', 'ssa', 'vtt', 'pgssub', 'dvdsub', 'dvbsub') for m in ('Embed', 'External')]}}, timeout=60)
    if r.get('ErrorCode') or not r.get('MediaSources'):
        raise Blad('Jellyfin nie może odtworzyć tego pliku.')
    z = next((z for z in r['MediaSources'] if z['Id'] == wersja), r['MediaSources'][0])
    sesja = r.get('PlaySessionId') or ''
    S = z.get('MediaStreams') or []

    def lista(typ, zewn):
        wew = [s for s in S if s.get('Type') == typ and not s.get('IsExternal')]
        dod = [s for s in S if s.get('Type') == typ and s.get('IsExternal')] if zewn else []
        return [{'nr': s['Index'], 'nazwa': s.get('DisplayTitle') or s.get('Title') or s.get('Codec') or '?', 'tid': n + 1} for n, s in enumerate(wew + dod)], dod
    A, _ = lista('Audio', False)
    N, dod = lista('Subtitle', True)
    a = audio if any(s['nr'] == audio for s in A) else z.get('DefaultAudioStreamIndex')
    n = napisy if napisy == -1 or any(s['nr'] == napisy for s in N) else z.get('DefaultSubtitleStreamIndex')
    baza = 'http://%s:%d/Videos/%s/' % (jellyfin.ADRES, jellyfin.PORT, i)
    p = {'id': i, 'wersja': z['Id'], 'sesja': sesja, 'dlugosc': jellyfin.sekundy(z.get('RunTimeTicks')), 'tytul': x.get('SeriesName') or x.get('Name', ''), 'ulubiony': jellyfin.widz(x)['ulubiony'],
         'pod': 'S%s:O%s · %s' % (x['ParentIndexNumber'], x['IndexNumber'], x.get('Name', '')) if x.get('SeriesName') and None not in (x.get('ParentIndexNumber'), x.get('IndexNumber'))
         else x.get('Name', '') if x.get('SeriesName') else str(x.get('ProductionYear') or ''),
         'audio': A, 'napisy': N, 'audio_nr': a if any(s['nr'] == a for s in A) else A[0]['nr'] if A else None, 'napisy_nr': n if any(s['nr'] == n for s in N) else -1,
         'url': baza + 'stream?' + urllib.parse.urlencode({'static': 'true', 'mediaSourceId': z['Id'], 'playSessionId': sesja, 'deviceId': jellyfin.urzadzenie()['urzadzenie']}),
         'pliki': [baza + '%s/Subtitles/%d/0/Stream.%s' % (z['Id'], s['Index'], 'ass' if s.get('Codec') in ('ass', 'ssa') else 'srt') for s in dod], 'poprzedni': None, 'nastepny': None,
         'szerokosc': max([s.get('Width') or 0 for s in S if s.get('Type') == 'Video'], default=0)}
    if x.get('SeriesId'):
        try:
            p.update(jf.sasiednie({'id': i, 'serial': x['SeriesId'].replace('-', '')}))
        except Blad:
            pass
    return p


class Gra:
    def __init__(self, plan, pozycja, jezyk):
        self.plan, self.poz, self.jezyk = None, 0.0, jezyk
        self.blad, self.pauza, self.zapis, self.n = '', False, 0, 0
        self.gotowe = False
        self.pisz = threading.Lock()
        self.ekran = ekran.film_start(plan['szerokosc'])
        if self.ekran:
            time.sleep(2)  # po zmianie trybu telewizor na chwile znika z listy kart dzwiekowych
        karta, dolby = _hdmi()
        for _ in range(20 if self.ekran and not karta else 0):
            time.sleep(.3)
            karta, dolby = _hdmi()
            if karta:
                break
        self.dolby = ','.join(dolby)
        self.oryginalne = bool(dolby) and _ustawienia().get('dzwiek') != 'stereo'
        try:
            os.remove(GNIAZDO)
        except OSError:
            pass
        o = ['mpv', *OPCJE, '--script=' + os.path.join(TU, 'telewizor.lua'), '--input-ipc-server=' + GNIAZDO]
        if karta:
            _wolna(karta)
            o.append('--audio-device=alsa/hdmi:CARD=%s,DEV=0' % karta)
        if self.oryginalne:
            o.append('--audio-spdif=' + self.dolby)
        if os.environ.get('BAKAJ_MPV_LOG'):
            o.append('--log-file=' + os.environ['BAKAJ_MPV_LOG'])
        e = {**os.environ, 'XDG_RUNTIME_DIR': KAT, 'WAYLAND_DISPLAY': os.environ.get('WAYLAND_DISPLAY') or 'wayland-0'}
        self.p = subprocess.Popen(o, env=e, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            self.g = self._polacz()
            self.wyslij('set_property', 'http-header-fields', ['Authorization: ' + jellyfin.naglowek()])
            for k in ('GO_BACK', 'ESC', 'STOP'):  # awaryjnie, gdyby skrypt z przyciskami nie dzialal
                self.wyslij('keybind', k, 'quit')
            for k, w in enumerate(('time-pos', 'pause', 'aid', 'sid')):
                self.wyslij('observe_property', k + 1, w)
            self.wczytaj(plan, pozycja)
        except BaseException:
            self.p.kill()
            self.p.wait()
            if self.ekran:
                ekran.film_koniec()
            raise
        threading.Thread(target=contextvars.copy_context().run, args=(self._petla,), daemon=True).start()  # to samo konto Jellyfina co przy wlaczeniu filmu

    def _polacz(self):
        for _ in range(80):
            if self.p.poll() is not None:
                break
            g = socket.socket(socket.AF_UNIX)
            try:
                g.connect(GNIAZDO)
                g.settimeout(1)
                return g
            except OSError:
                g.close()
                time.sleep(.1)
        raise OSError('mpv nie wystartowal')

    def wyslij(self, *a):
        with self.pisz:
            self.n += 1
            self.g.sendall(json.dumps({'command': a, 'request_id': self.n}).encode() + b'\n')

    def _dane(self):
        p = self.plan
        self.wyslij('set_property', 'user-data/bakaj', {
            't': TEKSTY[self.jezyk], 'tytul': p['tytul'], 'pod': p['pod'], 'audio': p['audio'], 'napisy': p['napisy'], 'dlugosc': p['dlugosc'], 'ulubiony': p['ulubiony'],
            'poprzedni': bool(p['poprzedni']), 'nastepny': bool(p['nastepny']), 'dolby': self.dolby, 'oryginalne': self.oryginalne, 'id': p['id']})

    def wczytaj(self, plan, pozycja):
        self.plan, self.poz, self.gotowe = plan, float(pozycja or 0), False
        self._dane()
        tid = lambda l, nr: next((s['tid'] for s in l if s['nr'] == nr), 'no')
        self.wyslij('set_property', 'sub-files', plan['pliki'])
        self.wyslij('set_property', 'pause', False)
        self.wyslij('loadfile', plan['url'], 'replace', -1, 'start=%.1f,aid=%s,sid=%s' % (self.poz, tid(plan['audio'], plan['audio_nr']), tid(plan['napisy'], plan['napisy_nr'])))
        self.zglos('start')

    def zglos(self, z):
        p = self.plan
        self.zapis = time.time()
        d = {'id': p['id'], 'wersja': p['wersja'], 'sesja': p['sesja'], 'metoda': 'DirectPlay', 'audio': p['audio_nr'], 'napisy': p['napisy_nr'], 'pauza': self.pauza,
             'pozycja': max(0, self.poz), 'zdarzenie': z}
        try:
            jf.postep(d)
        except Blad:
            pass  # film gra dalej; nastepna pozycja pojdzie za chwile

    def przejdz(self, k):
        o = self.plan[k]
        if not o:
            return
        self.zglos('stop')
        try:
            n = _plan(o['id'])
        except Blad as e:
            self.blad = str(e)
            return self.wyslij('quit')
        self.wczytaj(n, 0 if k == 'nastepny' and o['obejrzany'] else o['pozycja'])

    def _zdarzenie(self, e):
        t = e.get('event')
        if t == 'property-change':
            n, w = e.get('name'), e.get('data')
            if n == 'time-pos' and type(w) in (int, float) and self.gotowe:
                self.poz = w
            elif n == 'pause' and w is not None and w != self.pauza:
                self.pauza = bool(w)
                if self.gotowe:
                    self.zglos('trwa')
            elif n in ('aid', 'sid') and self.gotowe:
                l, k = ('audio', 'audio_nr') if n == 'aid' else ('napisy', 'napisy_nr')
                nr = next((s['nr'] for s in self.plan[l] if s['tid'] == w), None)
                if nr is not None or n == 'sid':
                    self.plan[k] = -1 if nr is None else nr
        elif t == 'file-loaded':
            self.gotowe = True
        elif t == 'end-file':
            if e.get('reason') == 'eof' and self.gotowe:
                self.poz = self.plan['dlugosc'] or self.poz
                if self.plan['nastepny']:
                    self.plan['nastepny']['pozycja'] = 0
                    self.przejdz('nastepny')
                else:
                    self.wyslij('quit')
            elif e.get('reason') in ('error', 'eof'):
                self.blad = 'Nie udało się odtworzyć filmu na telewizorze.'
                self.wyslij('quit')
        elif t == 'client-message':
            a = e.get('args') or []
            if a[:1] != ['bakaj']:
                return
            if a[1] in ('poprzedni', 'nastepny'):
                self.przejdz(a[1])
            elif a[1] == 'ulubiony':
                try:
                    self.plan['ulubiony'] = jf.ulubiony({'id': self.plan['id'], 'tak': not self.plan['ulubiony']})['ulubiony']
                except Blad:
                    pass
                self._dane()
            elif a[1] == 'dzwiek':
                self.oryginalne = a[2] == 'oryginalne' and bool(self.dolby)
                try:
                    with open(USTAW, 'w', encoding='utf-8') as f:
                        json.dump({'dzwiek': 'oryginalne' if self.oryginalne else 'stereo'}, f)
                except OSError:
                    pass
                self._dane()

    def _petla(self):
        global gra
        b = b''
        try:
            while True:
                if self.gotowe and time.time() - self.zapis > 10:
                    self.zglos('trwa')
                try:
                    c = self.g.recv(65536)
                except socket.timeout:
                    continue
                if not c:
                    break
                *l, b = (b + c).split(b'\n')
                for w in l:
                    try:
                        self._zdarzenie(json.loads(w))
                    except ValueError:
                        pass
        except OSError:
            pass
        finally:
            self.g.close()
            try:
                self.p.wait(5)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait()
            if self.ekran:
                ekran.film_koniec()
            self.zglos('stop')
            p = self.plan
            wynik.clear()
            wynik.update(blad=self.blad, id=p['id'], wersja=p['wersja'], audio=p['audio_nr'], napisy=p['napisy_nr'], pozycja=self.poz)
            if gra is self:
                gra = None


def graj(d):
    global gra
    i, w, a, n = jellyfin.ident(d), d.get('wersja'), jellyfin.nr_sciezki(d, 'audio'), jellyfin.nr_sciezki(d, 'napisy')
    if w is not None and not re.fullmatch(jellyfin.ID, str(w)):
        raise Blad('Nieprawidłowe dane.')
    poz = jellyfin.pozycja(d) / jellyfin.SEK
    if not shutil.which('mpv'):
        return {'brak': True}
    with blokada:
        stara = gra
        if stara:
            zatrzymaj({})
            for _ in range(60):
                if gra is not stara:
                    break
                time.sleep(.1)
        p = _plan(i, w, a, n)
        try:
            gra = Gra(p, poz, 'en' if d.get('jezyk') == 'en' else 'pl')
        except OSError:
            return {'brak': True}
    return {'gra': True}


def stan(d):
    g = gra
    return {'gra': True, 'id': g.plan['id']} if g else {'gra': False, **wynik}


def zatrzymaj(d):
    g = gra
    if g:
        try:
            g.wyslij('quit')
        except OSError:
            pass
    return True


GET = {}
POST = {'/api/jf-tv-graj': graj, '/api/jf-tv-stan': stan, '/api/jf-tv-stop': zatrzymaj}
