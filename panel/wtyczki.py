"""Smart plugi Shelly (Gen2 i nowsze): pobor pradu, wlaczanie i automatyczny restart zawieszonych urzadzen. Wzorem SONAR 2.40.1."""
import hashlib, ipaddress, json, os, re, secrets, sys, threading, time, urllib.error, urllib.request
import alerty, monitor, siec
from bakaj.core.bledy import Blad
from bakaj.core.polaczenia import lokalne
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony
from monitor import blok, prywatny, tekst

PLIK, PRAD, LOG, ENERGIA = (os.path.join(DANE, n) for n in ('wtyczki.json', 'prad.json', 'wtyczki-log.json', 'energia.json'))
ILE_LOGU = 300
odczyty = {}   # id -> {kiedy, ok, wlaczona, moc, napiecie, temp, licznik, blad}
stany = {}     # id reguly -> {faza, ...}
prad = jsony.wczytaj(PRAD, {})
suma = jsony.wczytaj(ENERGIA, {})   # id -> {od, wh, licznik}, nigdy nie zerowane
zapisano = {'t': 0, 'suma': 0}
obudz = threading.Event()


def dane():
    return dict({'wtyczki': [], 'reguly': [], 'cena': 1.22}, **jsony.wczytaj(PLIK, {}))


def haslo(i):
    return monitor.sekrety().get('wtyczka_' + i, '')


# ---------- polaczenie z wtyczka ----------
_o = lokalne()


def rpc(ip, metoda, h='', czas=5, **par):
    sciezka = '/rpc/' + metoda
    if par:
        sciezka += '?' + '&'.join('%s=%s' % (k, json.dumps(v)) for k, v in par.items())
    r = urllib.request.Request('http://%s%s' % (ip, sciezka))
    try:
        try:
            with _o.open(r, timeout=czas) as w:
                return json.loads(w.read(100000))
        except urllib.error.HTTPError as e:
            if e.code != 401:
                raise
            if not h:
                raise Blad('Wtyczka wymaga hasła.')
            p = dict(re.findall(r'(\w+)="?([^",]+)"?', e.headers.get('WWW-Authenticate', '')))
        f = hashlib.sha256 if p.get('algorithm', 'MD5').upper() == 'SHA-256' else hashlib.md5
        H = lambda t: f(t.encode()).hexdigest()
        cn, nc = secrets.token_hex(8), '00000001'
        odp = H(':'.join((H('admin:%s:%s' % (p['realm'], h)), p['nonce'], nc, cn, 'auth', H('GET:' + sciezka))))
        r.add_header('Authorization', 'Digest username="admin", realm="%s", nonce="%s", uri="%s", response="%s", qop=auth, nc=%s, cnonce="%s", algorithm=%s' % (
            p['realm'], p['nonce'], sciezka, odp, nc, cn, p.get('algorithm', 'MD5')))
        with _o.open(r, timeout=czas) as w:
            return json.loads(w.read(100000))
    except urllib.error.HTTPError as e:
        raise Blad('Hasło wtyczki jest nieprawidłowe.' if e.code == 401 else 'To nie jest Shelly Gen2 lub nowsze.' if e.code == 404 else 'Wtyczka zwróciła błąd %d.' % e.code)
    except (OSError, KeyError):
        raise Blad('Wtyczka %s nie odpowiada.' % ip)
    except ValueError:
        raise Blad('Pod adresem %s nie ma wtyczki Shelly Gen2 lub nowszej.' % ip)


def odczytaj(w):
    try:
        s = rpc(w['ip'], 'Switch.GetStatus', haslo(w['id']), id=w['kanal'])
        o = {'ok': True, 'wlaczona': s.get('output') is True, 'moc': s.get('apower'), 'napiecie': s.get('voltage'), 'temp': (s.get('temperature') or {}).get('tC'),
             'licznik': (s.get('aenergy') or {}).get('total'), 'blad': ''}
    except Blad as e:
        o = dict(odczyty.get(w['id'], {}), ok=False, blad=str(e))
    o['kiedy'] = int(time.time())
    odczyty[w['id']] = o
    if o['ok'] and o['licznik'] is not None:
        if w['pi']:
            policz(w['id'], o['licznik'])
        dolicz(w['id'], o['licznik'])
    return o


def start_systemu():
    return time.time() - float(open('/proc/uptime').read().split()[0])


def przyrost_licznika(byl, jest):
    if byl is None:
        return 0
    if jest >= byl:
        return jest - byl
    return jest if jest < byl / 2 else 0  # wyzerowany liczy od nowa; po zaniku pradu licznik cofa sie tylko troche


def dolicz(i, licznik):
    """Zuzycie od dodania wtyczki. Licznik jest we wtyczce, wiec po przerwie w dzialaniu panelu brakujaca energia sama sie dolicza."""
    t = time.time()
    with blok:
        if not any(w['id'] == i for w in dane()['wtyczki']):
            return
        nowa = i not in suma
        if nowa:  # to, co policzono przed wprowadzeniem stalego licznika
            p = prad if prad.get('wtyczka') == i else {}
            suma[i] = {'od': p.get('od', t), 'wh': p.get('wh', 0.0), 'licznik': licznik}
        s = suma[i]
        s.update(wh=s['wh'] + przyrost_licznika(s['licznik'], licznik), licznik=licznik)
        if nowa or t - zapisano['suma'] > 300:
            zapisano['suma'] = t
            jsony.zapisz(ENERGIA, suma)


def koszt(i, cena):
    """Zuzycie i koszt od poczatku oraz szacunek na miesiac: srednia od poczatku, a w pierwszej dobie obecny pobor."""
    s, o = suma.get(i), odczyty.get(i, {})
    if not s:
        return None
    godz = (time.time() - s['od']) / 3600
    moc = s['wh'] / godz if godz >= 24 else o.get('moc') if o.get('ok') else None
    return {'od': s['od'], 'wh': s['wh'], 'zl': s['wh'] / 1000 * cena, 'miesiac': None if moc is None else moc * 730 / 1000 * cena, 'srednia': godz >= 24}


def ustaw_cene(d):
    try:
        c = round(float(str(d.get('cena') or '').strip().replace(',', '.')), 4)
        assert 0 < c <= 100
    except (ValueError, AssertionError):
        raise Blad('Wpisz cenę za 1 kWh w złotych, np. 1,22.')
    with blok:
        jsony.zapisz(PLIK, dict(dane(), cena=c))
    return 'Zapisano cenę prądu.'


def policz(i, licznik):
    """Energia od startu Raspberry Pi: suma przyrostow licznika wtyczki (odporna na jego wyzerowanie)."""
    with open('/proc/sys/kernel/random/boot_id') as f:
        boot = f.read().strip()
    t = time.time()
    with blok:
        p = prad if prad.get('wtyczka') == i else {}
        przyrost = przyrost_licznika(p.get('licznik'), licznik)
        if p.get('boot') != boot:
            st = start_systemu()
            if st - p.get('t', 0) > 900:  # dawno nie bylo odczytu, liczymy od teraz
                przyrost = 0
                od = t
            else:
                od = st
            p = {'wtyczka': i, 'boot': boot, 'wh': 0.0, 'od': od}
        p = dict(p, wh=p['wh'] + przyrost, licznik=licznik, t=t)
        prad.clear()
        prad.update(p)
        if t - zapisano['t'] > 300:
            zapisano['t'] = t
            jsony.zapisz(PRAD, prad)


def pulpit():
    """Do kafelka „Dziala od”."""
    x = dane()
    w = next((w for w in x['wtyczki'] if w['pi']), None)
    if not w:
        return None
    o = odczyty.get(w['id'], {})
    p = prad if prad.get('wtyczka') == w['id'] else {}
    return {'nazwa': w['nazwa'], 'ok': o.get('ok'), 'moc': o.get('moc'), 'napiecie': o.get('napiecie'), 'wh': p.get('wh'), 'od': p.get('od'),
            'od_startu': bool(p) and p['od'] - start_systemu() < 900, 'blad': o.get('blad', ''), 'razem': koszt(w['id'], x['cena'])}


# ---------- ustawienia ----------
def znajdz(l, i, co):
    x = next((x for x in l if x['id'] == i), None)
    if not x:
        raise Blad('Nie ma już takiej %s. Odśwież stronę.' % co)
    return x


def liczba(d, k, od, do, opis):
    x = d.get(k)
    if isinstance(x, bool) or not isinstance(x, int) or not od <= x <= do:
        raise Blad('%s: wpisz liczbę od %d do %d.' % (opis, od, do))
    return x


def moje_ip():
    return {a.split('/')[0] for k in siec.karty() for a in k['adresy']}


def sprawdz_wtyczke(d):
    ip = str(d.get('ip') or '').strip()
    try:
        assert prywatny(ipaddress.IPv4Address(ip)) and ip not in moje_ip()
    except (ValueError, AssertionError):
        raise Blad('Podaj adres IP wtyczki z sieci domowej, np. 192.168.0.60.')
    return {'nazwa': tekst(d.get('nazwa'), 60, 'Nazwa') or 'Wtyczka ' + ip, 'ip': ip, 'kanal': liczba(d, 'kanal', 0, 3, 'Gniazdo'), 'pi': d.get('pi') is True}


def test(d):
    w = sprawdz_wtyczke(d)
    h = str(d.get('haslo') or '')
    if not h and d.get('id'):
        stara = znajdz(dane()['wtyczki'], d['id'], 'wtyczki')
        h = haslo(d['id']) if stara['ip'] == w['ip'] else ''  # hasla nie wysylamy pod inny adres
    i = rpc(w['ip'], 'Shelly.GetDeviceInfo')
    s = rpc(w['ip'], 'Switch.GetStatus', h, id=w['kanal'])
    return 'Działa: %s, %s%s.' % (tekst(i.get('app') or i.get('model') or 'Shelly', 60, 'Model'), 'włączona' if s.get('output') else 'wyłączona',
                                  ', pobiera %s W' % str(s['apower']).replace('.', ',') if s.get('apower') is not None else ', bez pomiaru prądu')


def zapisz_wtyczke(d):
    n = sprawdz_wtyczke(d)
    with blok:
        x, i = dane(), d.get('id')
        if any(w['ip'] == n['ip'] and w['kanal'] == n['kanal'] and w['id'] != i for w in x['wtyczki']):
            raise Blad('Ta wtyczka jest już na liście.')
        s = monitor.sekrety()
        if i:
            w = znajdz(x['wtyczki'], i, 'wtyczki')
            if w['ip'] != n['ip']:
                s.pop('wtyczka_' + i, None)
            if (w['ip'], w['kanal']) != (n['ip'], n['kanal']) and i in suma:
                suma[i]['licznik'] = None  # moze to inna wtyczka, z innym stanem licznika
            if n['pi'] and any(r['wtyczka'] == i for r in x['reguly']):
                raise Blad('Tej wtyczki używa reguła automatycznego restartu. Najpierw usuń regułę, żeby nie odciąć prądu serwerowi.')
            w.update(n)
        else:
            i = secrets.token_hex(5)
            x['wtyczki'].append(dict(n, id=i))
        if n['pi']:
            for w in x['wtyczki']:
                w['pi'] = w['id'] == i
        if d.get('haslo'):
            s['wtyczka_' + i] = str(d['haslo'])[:200]
        elif d.get('bez_hasla') is True:
            s.pop('wtyczka_' + i, None)
        monitor.zapisz_sekrety(s)
        jsony.zapisz(PLIK, x)
        odczyty.pop(i, None)
    obudz.set()
    return 'Zapisano wtyczkę.'


def usun_wtyczke(d):
    with blok:
        x = dane()
        w = znajdz(x['wtyczki'], d.get('id'), 'wtyczki')
        if any(r['wtyczka'] == w['id'] for r in x['reguly']):
            raise Blad('Tej wtyczki używa reguła automatycznego restartu. Najpierw usuń regułę.')
        x['wtyczki'].remove(w)
        s = monitor.sekrety()
        s.pop('wtyczka_' + w['id'], None)
        monitor.zapisz_sekrety(s)
        jsony.zapisz(PLIK, x)
        if suma.pop(w['id'], None):
            jsony.zapisz(ENERGIA, suma)
        odczyty.pop(w['id'], None)
    return 'Usunięto wtyczkę „%s” z panelu. Sama wtyczka działa dalej.' % w['nazwa']


def zajeta(i):
    return any(s.get('faza') in ('wylaczona', 'sprawdza') and s.get('wtyczka') == i for s in stany.values())


def przelacz(d):
    w = znajdz(dane()['wtyczki'], d.get('id'), 'wtyczki')
    co = d.get('co')
    if co not in ('wlacz', 'wylacz', 'restart'):
        raise Blad('Nieznana czynność.')
    if w['pi'] and co != 'wlacz':
        raise Blad('Ta wtyczka zasila Raspberry Pi. Panel jej nie wyłączy, bo odciąłby prąd sobie.')
    if zajeta(w['id']):
        raise Blad('Trwa automatyczny restart przez tę wtyczkę. Poczekaj, aż się skończy.')
    h = haslo(w['id'])
    if co == 'restart':
        rpc(w['ip'], 'Switch.Set', h, id=w['kanal'], on=False, toggle_after=10)
        t = 'Wyłączono „%s”. Wtyczka sama włączy się za 10 sekund.'
    else:
        rpc(w['ip'], 'Switch.Set', h, id=w['kanal'], on=co == 'wlacz')
        t = 'Włączono „%s”.' if co == 'wlacz' else 'Wyłączono „%s”.'
    dopisz({'kiedy': int(time.time()), 'regula': '', 'urzadzenie': '', 'wtyczka': w['nazwa'], 'wynik': 'ręcznie', 'kroki': [[int(time.time()), t % w['nazwa']]]})
    odczytaj(w)
    return t % w['nazwa']


def zapisz_regule(d):
    with blok:
        x, urz, i = dane(), monitor.urzadzenia(), d.get('id')
        u, w = monitor.znajdz(d.get('urzadzenie'), urz), znajdz(x['wtyczki'], d.get('wtyczka'), 'wtyczki')
        if w['pi']:
            raise Blad('Ta wtyczka zasila Raspberry Pi. Reguła odcięłaby prąd serwerowi.')
        if u['ip'] in moje_ip():
            raise Blad('To urządzenie to sam serwer, nie może restartować siebie.')
        if u['blokada']:
            raise Blad('„%s” ma w ustawieniach zakaz odłączania prądu.' % u['nazwa'])
        zal = str(d.get('zalezy') or '')
        if zal:
            if zal == u['id']:
                raise Blad('Urządzenie nie może zależeć od siebie.')
            monitor.znajdz(zal, urz)
        godz = []
        for k in ('godz_od', 'godz_do'):
            g = str(d.get(k) or '')
            if g and not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', g):
                raise Blad('Godzina ma postać 08:00.')
            godz.append(g)
        if bool(godz[0]) != bool(godz[1]):
            raise Blad('Podaj obie godziny albo zostaw obie puste.')
        n = {'urzadzenie': u['id'], 'wtyczka': w['id'], 'zalezy': zal, 'godz_od': godz[0], 'godz_do': godz[1],
             'offline': liczba(d, 'offline', 2, 1440, 'Ile minut bez odpowiedzi'), 'przerwa': liczba(d, 'przerwa', 5, 600, 'Ile sekund bez prądu'),
             'czekaj': liczba(d, 'czekaj', 1, 60, 'Ile minut na uruchomienie'), 'proby': liczba(d, 'proby', 1, 5, 'Liczba prób'),
             'odstep': liczba(d, 'odstep', 5, 1440, 'Odstęp między restartami'), 'mail_zle': d.get('mail_zle') is True, 'mail_ok': d.get('mail_ok') is True,
             'na_sucho': d.get('na_sucho') is True, 'wl': d.get('wl') is True}
        if any(r['urzadzenie'] == u['id'] and r['id'] != i for r in x['reguly']):
            raise Blad('„%s” ma już swoją regułę.' % u['nazwa'])
        if i:
            r = znajdz(x['reguly'], i, 'reguły')
            if stany.get(i, {}).get('faza') in ('wylaczona', 'sprawdza'):
                raise Blad('Reguła właśnie działa. Poczekaj, aż skończy.')
            r.update(n)
        else:
            i = secrets.token_hex(5)
            x['reguly'].append(dict(n, id=i))
        stany.pop(i, None)
        jsony.zapisz(PLIK, x)
    return 'Zapisano regułę.'


def usun_regule(d):
    with blok:
        x = dane()
        r = znajdz(x['reguly'], d.get('id'), 'reguły')
        if stany.get(r['id'], {}).get('faza') in ('wylaczona', 'sprawdza'):
            raise Blad('Reguła właśnie działa. Poczekaj, aż skończy.')
        x['reguly'].remove(r)
        stany.pop(r['id'], None)
        jsony.zapisz(PLIK, x)
    alerty_zamknij(r['id'])
    return 'Usunięto regułę.'


def odblokuj(d):
    r = znajdz(dane()['reguly'], d.get('id'), 'reguły')
    with blok:
        stany.pop(r['id'], None)
    alerty_zamknij(r['id'])
    return 'Reguła znów czuwa.'


def alerty_zamknij(i):
    with alerty.blok:
        if 'plug|' + i in alerty.aktywne:
            alerty.zamknij('plug|' + i)


def dopisz(wpis):
    with blok:
        l = jsony.wczytaj(LOG, [])
        jsony.zapisz(LOG, (l + [wpis])[-ILE_LOGU:])


# ---------- automatyczny restart ----------
def przeszkoda(r, u, w, d):
    t, l = time.localtime(), monitor.linie
    g = '%02d:%02d' % (t.tm_hour, t.tm_min)
    if u['blokada']:
        return 'urządzenie ma zakaz odłączania prądu'
    if r['godz_od'] and not (r['godz_od'] <= g < r['godz_do'] if r['godz_od'] <= r['godz_do'] else g >= r['godz_od'] or g < r['godz_do']):
        return 'poza godzinami %s–%s' % (r['godz_od'], r['godz_do'])
    if l.get('internet', {}).get('dol'):
        return 'nie działa internet, więc problem może być gdzie indziej'
    if r['zalezy'] and l.get(r['zalezy'], {}).get('dol'):
        return 'nie działa urządzenie, od którego to zależy'
    urz = monitor.urzadzenia()
    dol = sum(1 for x in urz if l.get(x['id'], {}).get('dol'))
    if len(urz) >= 4 and dol >= 3 and dol * 2 >= len(urz):
        return 'nie odpowiada %d z %d urządzeń, więc to awaria sieci' % (dol, len(urz))
    if zajeta(w['id']):
        return 'wtyczka jest zajęta inną regułą'
    return ''


def krok(s, t):
    s['kroki'].append([int(time.time()), t])


def zakoncz(r, s, u, w, wynik, mail):
    dopisz({'kiedy': s['start'], 'regula': r['id'], 'urzadzenie': u['nazwa'], 'wtyczka': w['nazwa'], 'wynik': wynik, 'kroki': s['kroki']})
    if mail:
        alerty.wyslij_potem('Smart plug: %s, %s' % (u['nazwa'], wynik),
                            '\n'.join('%s  %s' % (time.strftime('%H:%M:%S', time.localtime(t)), x) for t, x in s['kroki']))


def odetnij(r, s, u, w):
    s['proba'] += 1
    o = odczytaj(w)
    if not o['ok'] or not o['wlaczona']:
        krok(s, 'Wtyczka nie odpowiada: %s' % o['blad'] if not o['ok'] else 'Wtyczka jest wyłączona ręcznie, więc zostaje tak, jak jest.')
        s.update(faza='czuwa', po=time.time() + r['odstep'] * 60, powod='wtyczka nie odpowiada' if not o['ok'] else 'wtyczka jest wyłączona')
        return zakoncz(r, s, u, w, 'nieudany', r['mail_zle'])
    try:
        # wtyczka sama wlaczy prad, nawet gdyby panel w tym czasie przestal dzialac
        rpc(w['ip'], 'Switch.Set', haslo(w['id']), id=w['kanal'], on=False, toggle_after=r['przerwa'])
    except Blad as e:
        krok(s, 'Nie udało się wyłączyć prądu: %s' % e)
        s.update(faza='czuwa', po=time.time() + r['odstep'] * 60, powod='błąd wtyczki')
        return zakoncz(r, s, u, w, 'nieudany', r['mail_zle'])
    krok(s, 'Próba %d z %d: wyłączono prąd na %d s.' % (s['proba'], r['proby'], r['przerwa']))
    s.update(faza='wylaczona', do=time.time() + r['przerwa'] + 3, wtyczka=w['id'])


def regula(r, urz, wt):
    u, w = next((x for x in urz if x['id'] == r['urzadzenie']), None), next((x for x in wt if x['id'] == r['wtyczka']), None)
    s = stany.setdefault(r['id'], {'faza': 'czuwa', 'po': 0, 'powod': ''})
    if not u or not w:
        s.update(faza='czuwa', powod='brakuje urządzenia lub wtyczki')
        return
    l, t = monitor.linie.get(u['id'], {}), time.time()
    dol, symulacja = l.get('dol'), u['id'] in monitor.symulacje
    if s['faza'] == 'wylaczona':
        if t < s['do']:
            return
        o = odczytaj(w)
        if not o['ok'] or not o['wlaczona']:
            try:
                rpc(w['ip'], 'Switch.Set', haslo(w['id']), id=w['kanal'], on=True)
                krok(s, 'Wtyczka nie włączyła się sama, panel ją włączył.')
            except Blad as e:
                if t - s['do'] < 120:
                    return
                krok(s, 'Nie udało się włączyć prądu: %s' % e)
        else:
            krok(s, 'Prąd znów jest. Czekam, aż urządzenie wstanie (do %d min).' % r['czekaj'])
        s.update(faza='sprawdza', do=t + r['czekaj'] * 60, od=t)
        monitor.obudz.set()
    elif s['faza'] == 'sprawdza':
        o = monitor.ostatnie.get(u['id'], {})
        if o.get('ok') and (o.get('widziane') or 0) > s['od']:
            krok(s, 'Urządzenie znów odpowiada.')
            s.update(faza='czuwa', po=t + r['odstep'] * 60, powod='')
            zakoncz(r, s, u, w, 'urządzenie wróciło', r['mail_ok'])
        elif t > s['do']:
            krok(s, 'Urządzenie nadal nie odpowiada.')
            if s['proba'] < r['proby']:
                return odetnij(r, s, u, w)
            s.update(faza='zablokowana', powod='%d prób nie pomogło' % s['proba'])
            with alerty.blok:
                if 'plug|' + r['id'] not in alerty.aktywne:
                    alerty.otworz('plug|' + r['id'], 'wtyczka', 'Restart przez smart plug nie pomógł: %s' % u['nazwa'], None, '', '' if r['mail_zle'] else 'Wyłączony w regule')
            zakoncz(r, s, u, w, 'restart nie pomógł', False)
    elif s['faza'] == 'zablokowana':
        if not dol and l.get('gora'):
            stany.pop(r['id'], None)
            alerty_zamknij(r['id'])
    else:
        s['powod'] = ''
        if not r['wl'] or not dol or t - dol < r['offline'] * 60 or t < s['po']:
            return
        s['powod'] = przeszkoda(r, u, w, dane())
        if s['powod']:
            return
        s.update(kroki=[], start=int(t), proba=0)
        krok(s, 'Urządzenie nie odpowiada od %s.' % time.strftime('%H:%M', time.localtime(dol)))
        if r['na_sucho'] or symulacja:
            krok(s, 'Tryb próbny: w tym miejscu panel wyłączyłby prąd na %d s.' % r['przerwa'])
            s['po'] = t + r['odstep'] * 60
            return zakoncz(r, s, u, w, 'próba na sucho', False)
        odetnij(r, s, u, w)


def petla():
    while True:
        obudz.clear()
        x = dane()
        t = time.time()
        for w in x['wtyczki']:
            if t - odczyty.get(w['id'], {}).get('kiedy', 0) >= (14 if w['pi'] else 60):
                threading.Thread(target=odczytaj, args=(w,), daemon=True).start()
                odczyty.setdefault(w['id'], {'ok': None, 'blad': ''})['kiedy'] = int(t)
        urz = monitor.urzadzenia() if x['reguly'] else []
        for r in x['reguly']:
            try:
                regula(r, urz, x['wtyczki'])
            except Exception as e:
                print('smart plug: %r' % e, file=sys.stderr, flush=True)
        obudz.wait(5)


def stan():
    x, s = dane(), monitor.sekrety()
    return {'wtyczki': [dict(w, odczyt=odczyty.get(w['id']), razem=koszt(w['id'], x['cena']), ma_haslo='wtyczka_' + w['id'] in s) for w in x['wtyczki']],
            'reguly': [dict(r, stan={k: stany.get(r['id'], {}).get(k) for k in ('faza', 'powod', 'po', 'do')}) for r in x['reguly']],
            'urzadzenia': [{'id': u['id'], 'nazwa': u['nazwa'], 'ip': u['ip']} for u in monitor.urzadzenia()],
            'log': jsony.wczytaj(LOG, [])[::-1][:100], 'prad': pulpit(), 'cena': x['cena']}


GET = {'/api/wtyczki': stan}
POST = {'/api/wtyczka': zapisz_wtyczke, '/api/prad-cena': ustaw_cene, '/api/wtyczka-test': test, '/api/wtyczka-usun': usun_wtyczke, '/api/wtyczka-przelacz': przelacz,
        '/api/regula': zapisz_regule, '/api/regula-usun': usun_regule, '/api/regula-odblokuj': odblokuj}
