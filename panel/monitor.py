"""Monitoring urzadzen: VLAN-y, kategorie, ping co X sekund, historia, alerty. Wzorem SONAR 2.40.1.

Dane leza poza folderem panelu (DANE), klucze i hasla osobno w SEKRETY (0600), nigdy nie wracaja do przegladarki.
"""
import collections, concurrent.futures, csv, errno, io, ipaddress, json, os, re, secrets, select, socket, sqlite3, struct
import subprocess, sys, threading, time
import alerty, siec
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE, TAJNE
from bakaj.storage import jsony

SEKRETY = os.path.join(TAJNE, 'siec-sekrety.json')
KONFIG = os.path.join(DANE, 'konfig.json')
URZADZENIA = os.path.join(DANE, 'urzadzenia.json')
LINIE = os.path.join(DANE, 'linie.json')
BAZA = os.path.join(DANE, 'pingi.db')
DNI = 30
PINGI = (5, 15, 30, 60, 120, 300, 600, 900, 1800)
SYMULACJA_S = 600
INTERNET = '1.1.1.1'
IKONY = ('dom', 'siec', 'wifi', 'lan', 'karta', 'dyski', 'cpu', 'glob', 'film', 'udzial', 'skan', 'ustaw')
KATEGORIE = [('router', 'Router i firewall', '#ef4444', 'glob'), ('switch', 'Switche', '#10b981', 'lan'),
             ('wifi', 'Punkty Wi-Fi', '#06b6d4', 'wifi'), ('serwery', 'Serwery', '#3b82f6', 'cpu'),
             ('nas', 'Dyski NAS', '#8b5cf6', 'dyski'), ('tv', 'Telewizory i audio', '#f59e0b', 'film'),
             ('iot', 'Smart home', '#ec4899', 'dom'), ('inne', 'Inne', '#94a3b8', 'karta')]
blok = threading.RLock()
os.makedirs(DANE, mode=0o700, exist_ok=True)


# ---------- ustawienia ----------
def konfig():
    k = jsony.wczytaj(KONFIG, {})
    k.setdefault('vlany', [])
    k.setdefault('kategorie', [dict(zip(('id', 'nazwa', 'kolor', 'ikona'), x)) for x in KATEGORIE])
    k['nazwy'] = {n: k.get('nazwy', {}).get(n, True) for n in ('dns', 'netbios', 'mdns', 'upnp', 'producent')}
    k.pop('unifi', None)  # usuniete w 1.75.0
    k['ping'] = dict({'co': 60, 'prog': 2}, **k.get('ping', {}))
    k.setdefault('plany', {})
    return k


def zmien_konfig(**zmiany):
    with blok:
        k = konfig()
        k.update(zmiany)
        jsony.zapisz(KONFIG, k)


def sekrety():
    return jsony.wczytaj(SEKRETY, {})


def zapisz_sekrety(s):
    jsony.zapisz_tajne(SEKRETY, s)


def tekst(x, ile, opis, wymagany=False):
    x = re.sub(r'[\x00-\x1f]+', ' ', str(x or '')).strip()
    if len(x) > ile:
        raise Blad('%s: najwyżej %d znaków.' % (opis, ile))
    if wymagany and not x:
        raise Blad('%s: wpisz wartość.' % opis)
    return x


def prywatny(ip):
    return ip.is_private and not ip.is_loopback and not ip.is_link_local and not ip.is_unspecified and not ip.is_multicast


def czysty_mac(m):
    h = re.sub(r'[^0-9a-f]', '', str(m or '').lower())
    return ':'.join(re.findall('..', h)) if len(h) == 12 else ''


def ustaw_vlany(d):
    wynik, byly = [], set()
    for v in d.get('vlany') or []:
        try:
            nr = int(v.get('nr'))
        except (TypeError, ValueError):
            nr = 0
        if not 1 <= nr <= 4094:
            raise Blad('Numer VLAN to liczba od 1 do 4094.')
        if nr in byly:
            raise Blad('VLAN %d jest wpisany dwa razy.' % nr)
        byly.add(nr)
        s = str(v.get('siec') or '').strip()
        if s:
            try:
                n = ipaddress.IPv4Network(s, strict=False)
                assert prywatny(n.network_address) and 16 <= n.prefixlen <= 30
            except (ValueError, AssertionError):
                raise Blad('VLAN %d: podaj sieć z maską, np. 192.168.20.0/24.' % nr)
            s = str(n)
        wynik.append({'nr': nr, 'nazwa': tekst(v.get('nazwa'), 40, 'Nazwa VLAN %d' % nr, True), 'siec': s})
    wynik.sort(key=lambda v: v['nr'])
    with blok:
        zmien_konfig(vlany=wynik)
        l = urzadzenia()
        for u in l:
            if u['vlan'] not in byly:
                u['vlan'] = None
        jsony.zapisz(URZADZENIA, l)
    return 'Zapisano VLAN-y.'


def ustaw_kategorie(d):
    wynik = []
    for k in d.get('kategorie') or []:
        kolor, ikona, i = str(k.get('kolor')), str(k.get('ikona')), str(k.get('id') or '')
        if not re.fullmatch(r'#[0-9a-fA-F]{6}', kolor) or ikona not in IKONY:
            raise Blad('Wybierz kolor i ikonę kategorii.')
        wynik.append({'id': i if re.fullmatch(r'[a-z0-9]{2,12}', i) else secrets.token_hex(4),
                      'nazwa': tekst(k.get('nazwa'), 40, 'Nazwa kategorii', True), 'kolor': kolor, 'ikona': ikona})
    if len({k['id'] for k in wynik}) < len(wynik) or len({k['nazwa'].lower() for k in wynik}) < len(wynik):
        raise Blad('Dwie kategorie mają taką samą nazwę.')
    with blok:
        zmien_konfig(kategorie=wynik)
        l, sa = urzadzenia(), {k['id'] for k in wynik}
        for u in l:
            if u['kat'] not in sa:
                u['kat'] = ''
        jsony.zapisz(URZADZENIA, l)
    return 'Zapisano kategorie.'


def ustaw_nazwy(d):
    with blok:
        zmien_konfig(nazwy={n: d.get(n) is True for n in konfig()['nazwy']})
    return 'Zapisano ustawienia wykrywania.'


def vlan_adresu(ip, vlany):
    a = ipaddress.ip_address(ip)
    return next((v['nr'] for v in vlany if v['siec'] and a in ipaddress.ip_network(v['siec'])), None)


# ---------- ping (gniazda ICMP bez uprawnien roota) ----------
def adres(cel):
    try:
        return str(ipaddress.IPv4Address(cel))
    except ValueError:
        return socket.getaddrinfo(cel, None, socket.AF_INET)[0][4][0]


def ping(ip, czas=1.0, rozmiar=32, ttl=128, karta=None, nr=1):
    """ok, ms, ttl odpowiedzi, skad przyszla, stan: '' | brak | ttl | nieosiagalny | blad"""
    w = {'ok': False, 'ms': None, 'ttl': None, 'skad': '', 'stan': 'brak'}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP) as s:
            for opcja, v in ((2, ttl), (11, 1), (12, 1)):  # IP_TTL, IP_RECVERR, IP_RECVTTL
                s.setsockopt(socket.SOL_IP, opcja, v)
            if karta:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, karta.encode())
            s.setblocking(False)
            p = select.poll()
            p.register(s, select.POLLIN | select.POLLERR)
            t0 = time.perf_counter()
            s.sendto(struct.pack('>BBHHH', 8, 0, 0, 0, nr & 0xffff) + bytes(rozmiar), (ip, 0))
            while (zostalo := t0 + czas - time.perf_counter()) > 0:
                if not p.poll(zostalo * 1000 + 1):
                    break
                ms = round((time.perf_counter() - t0) * 1000, 1)
                try:
                    dane, anc, _, skad = s.recvmsg(65535, 512)
                    if dane[:1] == b'\0':
                        for poziom, typ, x in anc:
                            if (poziom, typ) == (socket.SOL_IP, 2):
                                w['ttl'] = struct.unpack('i', x[:4])[0]
                        w.update(ok=True, ms=ms, skad=skad[0], stan='')
                        break
                except OSError:
                    pass
                try:
                    _, anc, _, _ = s.recvmsg(65535, 512, socket.MSG_ERRQUEUE)
                except OSError:
                    continue
                for poziom, typ, x in anc:
                    if (poziom, typ) == (socket.SOL_IP, 11):
                        kod, zrodlo, itype = struct.unpack('=IBB', x[:6])
                        if zrodlo == 2 and len(x) >= 24:
                            w.update(ms=ms, skad=socket.inet_ntoa(x[20:24]))
                        w['stan'] = 'ttl' if itype == 11 else 'nieosiagalny'
                break
    except OSError as e:
        w['stan'] = 'nieosiagalny' if e.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH) else 'blad'
    return w


# ---------- urzadzenia ----------
def urzadzenia():
    return jsony.wczytaj(URZADZENIA, [])


def znajdz(i, lista=None):
    u = next((u for u in (urzadzenia() if lista is None else lista) if u['id'] == i), None)
    if not u:
        raise Blad('Nie ma już takiego urządzenia. Odśwież stronę.')
    return u


def sprawdz_urzadzenie(d, lista, k, swoje=None):
    cel = str(d.get('ip') or '').strip()
    try:
        assert prywatny(ipaddress.IPv4Address(cel))
    except (ValueError, AssertionError):
        if re.fullmatch(r'[\d.]+', cel) or not re.fullmatch(r'(?=.{1,253}$)[A-Za-z0-9_]([A-Za-z0-9_-]{0,62})(\.[A-Za-z0-9_][A-Za-z0-9_-]{0,62})*', cel):
            raise Blad('Podaj adres IP z sieci domowej, np. 192.168.0.50, albo nazwę urządzenia.')
    mac = str(d.get('mac') or '').strip()
    if mac and not czysty_mac(mac):
        raise Blad('Adres MAC ma postać aa:bb:cc:dd:ee:ff.')
    if any(u['ip'].lower() == cel.lower() and u['id'] != swoje for u in lista):
        raise Blad('Urządzenie %s jest już na liście.' % cel)
    url = tekst(d.get('url'), 300, 'Link')
    if url and not re.match(r'https?://[^\s/]', url):
        url = 'http://' + url
    if re.search(r'[\s"<>]', url):
        raise Blad('Link jest nieprawidłowy.')
    vlan = d.get('vlan')
    if vlan in ('', None):
        try:
            vlan = vlan_adresu(cel, k['vlany'])
        except ValueError:
            vlan = None
    elif not any(str(v['nr']) == str(vlan) for v in k['vlany']):
        raise Blad('Nie ma VLAN %s. Najpierw dodaj go w Ustawieniach.' % tekst(vlan, 40, 'VLAN'))
    kat = str(d.get('kat') or '')
    kat = next((x['id'] for x in k['kategorie'] if kat and kat.lower() in (x['id'], x['nazwa'].lower())), '')
    return {'nazwa': tekst(d.get('nazwa'), 80, 'Nazwa') or cel, 'ip': cel, 'mac': czysty_mac(mac), 'kat': kat, 'url': url,
            'vlan': None if vlan is None else int(vlan), 'notatki': tekst(d.get('notatki'), 200, 'Notatki'),
            'dol': d.get('dol') is True, 'gora': d.get('gora') is True, 'pauza': d.get('pauza') is True,
            'gwiazdka': d.get('gwiazdka') is True, 'blokada': d.get('blokada') is True}


def zapisz_urzadzenie(d):
    with blok:
        l, i = urzadzenia(), d.get('id')
        if i:
            u = znajdz(i, l)
            nowe = sprawdz_urzadzenie(d, l, konfig(), i)
            if nowe['ip'] != u['ip']:
                linie.pop(i, None)
                zakoncz_alert(i, False)
            u.update(nowe)
        else:
            if len(l) >= 300:
                raise Blad('Lista może mieć najwyżej 300 urządzeń.')
            l.append(dict(sprawdz_urzadzenie(d, l, konfig()), id=secrets.token_hex(5)))
        jsony.zapisz(URZADZENIA, l)
    obudz.set()
    return 'Zapisano urządzenie.' if i else 'Dodano urządzenie do monitorowania.'


def dodaj_wiele(d):
    """Kolumny: nazwa, IP, MAC, VLAN, kategoria, notatki. Bez {zapisz: true} tylko sprawdza."""
    t = str(d.get('csv') or '')
    sep = max(',;\t', key=t.count)
    wynik, dobre = [], []
    with blok:
        l, k = urzadzenia(), konfig()
        for w in csv.reader(io.StringIO(t), delimiter=sep):
            w = [x.strip() for x in w] + [''] * 6
            if not any(w) or w[1].lower() in ('ip', 'adres ip', 'ip address'):
                continue
            x = dict(zip(('nazwa', 'ip', 'mac', 'vlan', 'kat', 'notatki'), w), dol=True, gora=True)
            try:
                u = dict(sprawdz_urzadzenie(x, l + dobre, k), id=secrets.token_hex(5))
                dobre.append(u)
                wynik.append({'nazwa': u['nazwa'], 'ip': u['ip'], 'blad': ''})
            except Blad as e:
                wynik.append({'nazwa': w[0][:80], 'ip': w[1][:60], 'blad': str(e)})
            if len(wynik) > 300:
                raise Blad('Najwyżej 300 wierszy naraz.')
        if d.get('zapisz') is True:
            if not dobre or len(l) + len(dobre) > 300:
                raise Blad('Nie ma czego dodać albo lista przekroczy 300 urządzeń.')
            jsony.zapisz(URZADZENIA, l + dobre)
            obudz.set()
            return 'Dodano urządzenia: %d.' % len(dobre)
    if not wynik:
        raise Blad('Wklej co najmniej jeden wiersz, np. Drukarka,192.168.0.50')
    return wynik


def czynnosc(d):
    i, co = d.get('id'), d.get('co')
    with blok:
        l = urzadzenia()
        u = znajdz(i, l)
        if co == 'usun':
            zakoncz_alert(i, False)
            linie.pop(i, None)
            ostatnie.pop(i, None)
            symulacje.pop(i, None)
            jsony.zapisz(URZADZENIA, [x for x in l if x['id'] != i])
            with baza() as b:
                b.execute('DELETE FROM ping WHERE u=?', (i,))
            return 'Usunięto „%s” razem z historią.' % u['nazwa']
        if co in ('pauza', 'gwiazdka'):
            u[co] = not u[co]
            jsony.zapisz(URZADZENIA, l)
            return ('Wstrzymano maile o „%s”.' if u[co] else 'Wznowiono maile o „%s”.') % u['nazwa'] if co == 'pauza' else 'Zapisano.'
        if co == 'symulacja':
            if i in symulacje:
                symulacje.pop(i)
                obudz.set()
                return 'Koniec symulacji. Urządzenie wróci do normalnego stanu przy najbliższym pingu.'
            if linie.get(i, {}).get('dol'):
                raise Blad('To urządzenie naprawdę nie odpowiada, więc nie ma czego symulować.')
            symulacje[i] = time.time() + SYMULACJA_S
            obudz.set()
            return 'Symuluję awarię „%s” przez 10 minut. Alert pojawi się po %d nieudanych pingach.' % (u['nazwa'], konfig()['ping']['prog'])
    raise Blad('Nieznana czynność.')


# ---------- pingowanie w kolko ----------
linie = {}       # id -> {gora, dol, bledy, pierwszy, kiedy}: od kiedy dziala / nie dziala
ostatnie = {}    # id -> {ok, ms, hist, widziane}
symulacje = {}
obudz = threading.Event()
runda = {'kiedy': None, 'zapis': 0}
bufor = []


def baza():
    b = sqlite3.connect(BAZA, timeout=20)
    b.execute('CREATE TABLE IF NOT EXISTS ping(u TEXT, t INTEGER, ms REAL, PRIMARY KEY(u, t)) WITHOUT ROWID')
    return b


def spisz(wszystko=False):
    """Zapis najwyzej raz na minute, zeby nie zuzywac karty pamieci."""
    with blok:
        if not bufor or not (wszystko or time.time() - bufor[0][1] >= 55):
            return
        paczka = bufor[:]
        bufor.clear()
        b = baza()
        with b:
            b.executemany('INSERT OR REPLACE INTO ping VALUES(?,?,?)', paczka)
        b.close()


def linia(i, ok, t, prog):
    """Zwraca 'dol' / 'gora' przy zmianie ze znanego stanu."""
    l = linie.setdefault(i, {'gora': None, 'dol': None, 'bledy': 0, 'pierwszy': None, 'kiedy': t})
    if t - l['kiedy'] > 3600:  # panel nie dzialal, nie wiadomo, co bylo w miedzyczasie
        l.update(gora=None, dol=None, bledy=0, pierwszy=None)
    l['kiedy'], zmiana = t, None
    if ok:
        l.update(bledy=0, pierwszy=None)
        if not l['gora']:
            zmiana = 'gora' if l['dol'] else None
            l.update(gora=t, poprz=l['dol'], dol=None)
    else:
        l['bledy'] += 1
        l['pierwszy'] = l['pierwszy'] or t
        if l['bledy'] >= prog and not l['dol']:
            zmiana = 'dol' if l['gora'] else None
            l.update(dol=l['pierwszy'], gora=None)
    return zmiana


def zakoncz_alert(i, mailem=True):
    with alerty.blok:
        a = alerty.aktywne.get('urz:' + i)
        if a:
            alerty.zamknij('urz:' + i)
    return a


def powiadom(u, zmiana, l, test):
    gdzie = '%s (%s)' % (u['nazwa'], u['ip'])
    if zmiana == 'dol':
        powod = '' if u['dol'] and not u['pauza'] else 'Wstrzymany dla tego urządzenia' if u['pauza'] else 'Wyłączony dla tego urządzenia'
        with alerty.blok:
            if 'urz:' + u['id'] not in alerty.aktywne:
                alerty.otworz('urz:' + u['id'], 'urzadzenie', '%s%s nie odpowiada' % ('TEST: ' if test else '', gdzie), None, '', powod)
    else:
        a = zakoncz_alert(u['id'])
        if a and u['gora'] and not u['pauza']:
            alerty.wyslij_potem('%s%s znowu działa' % ('TEST: ' if a['tekst'].startswith('TEST') else '', gdzie),
                                'Nie odpowiadało przez %s.' % alerty.czas(int(time.time()) - a['start']))


def jedna_runda():
    k, lista, t = konfig()['ping'], urzadzenia(), int(time.time())

    def sprawdz(cel):
        try:
            return ping(adres(cel))
        except OSError:
            return {'ok': False, 'ms': None}
    with concurrent.futures.ThreadPoolExecutor(32) as p:
        internet, wyniki = p.submit(sprawdz, INTERNET), list(p.map(sprawdz, [u['ip'] for u in lista]))
        internet = internet.result()
    with blok:
        przed = json.dumps([(i, l['gora'], l['dol']) for i, l in linie.items()])
        linia('internet', internet['ok'], t, 3)
        sa = {u['id']: u for u in urzadzenia()}
        for u, w in zip(lista, wyniki):
            if sa.get(u['id'], {}).get('ip') != u['ip']:
                continue
            u = sa[u['id']]
            test = symulacje.get(u['id'], 0) > time.time()
            if not test:
                symulacje.pop(u['id'], None)
                bufor.append((u['id'], t, w['ms'] if w['ok'] else None))
            ok = w['ok'] and not test
            o = ostatnie.setdefault(u['id'], {'hist': collections.deque(maxlen=30), 'widziane': None})
            o.update(ok=ok, ms=w['ms'] if ok else None, widziane=t if ok else o['widziane'])
            o['hist'].append(ok)
            zmiana = linia(u['id'], ok, t, k['prog'])
            if zmiana:
                powiadom(u, zmiana, linie[u['id']], test)
            elif ok and 'urz:' + u['id'] in alerty.aktywne:  # po dluzszej przerwie w pracy panelu
                zakoncz_alert(u['id'])
        runda['kiedy'] = t
        if t - runda['zapis'] > 600 or przed != json.dumps([(i, l['gora'], l['dol']) for i, l in linie.items()]):
            runda['zapis'] = t
            jsony.zapisz(LINIE, linie)
    spisz()
    return k['co']


def petla():
    with blok:
        linie.update(jsony.wczytaj(LINIE, {}))
        b = baza()
        for u in urzadzenia():
            h = [r[0] for r in b.execute('SELECT ms FROM ping WHERE u=? ORDER BY t DESC LIMIT 30', (u['id'],))]
            if h:
                ostatnie[u['id']] = {'hist': collections.deque([x is not None for x in h[::-1]], 30), 'widziane': None, 'ok': None, 'ms': None}
        b.close()
    while True:
        t0, co = time.monotonic(), 60
        obudz.clear()
        try:
            co = jedna_runda()
        except Exception as e:
            print('monitor: %r' % e, file=sys.stderr, flush=True)
        if obudz.wait(max(1, co - (time.monotonic() - t0))):
            time.sleep(0.5)


def przytnij(dni=DNI):
    with blok:
        spisz(True)
        b = baza()
        with b:
            b.execute('DELETE FROM ping WHERE t<?', (int(time.time()) - dni * 86400,))
        if not dni:  # po wyczyszczeniu; codziennie szkoda karty pamieci
            b.execute('VACUUM')
        b.close()


# ---------- dane dla panelu ----------
def stan():
    with blok:
        k, wynik = konfig(), []
        for u in urzadzenia():
            o, l = ostatnie.get(u['id'], {}), linie.get(u['id'], {})
            wynik.append(dict(u, ok=o.get('ok'), ms=o.get('ms'), hist=list(o.get('hist', [])), widziane=o.get('widziane'),
                              nie_dziala=l.get('dol'), od=l.get('gora'), symulacja=u['id'] in symulacje))
        n = linie.get('internet', {})
        return {'urzadzenia': wynik, 'kategorie': k['kategorie'], 'vlany': k['vlany'], 'ping': k['ping'], 'runda': runda['kiedy'],
                'internet': None if not n else not n.get('dol'), 'poczta': bool(alerty.mail_konfig().get('wl'))}


def ustawienia():
    k = konfig()
    return {'vlany': k['vlany'], 'kategorie': k['kategorie'], 'ikony': IKONY, 'nazwy': k['nazwy']}


def statystyki(d):
    u, g = znajdz(d.get('id')), d.get('godziny')
    if g not in (6, 24, 72, 168, 720):
        raise Blad('Nieprawidłowy zakres.')
    k, teraz = konfig()['ping'], int(time.time())
    od = teraz - g * 3600
    spisz(True)
    b = baza()
    w = b.execute('SELECT t, ms FROM ping WHERE u=? AND t>=? ORDER BY t', (u['id'], od)).fetchall()
    b.close()
    dobre = [ms for _, ms in w if ms is not None]
    przerwy, seria, pop = [], [], None

    def koniec(t):
        if len(seria) >= k['prog']:
            przerwy.append({'od': seria[0], 'do': t})
        seria.clear()
    for t, ms in w:
        if pop and t - pop > 3 * max(k['co'], 60):  # dziura w pomiarach
            koniec(pop)
        if ms is None:
            seria.append(t)
        else:
            koniec(t)
        pop = t
    if len(seria) >= k['prog']:
        przerwy.append({'od': seria[0], 'do': None if linie.get(u['id'], {}).get('dol') else pop})
    krok = max(k['co'], g * 3600 // 240)
    kosze = {}
    for t, ms in w:
        x = kosze.setdefault((t - od) // krok, [0, 0, 0.0, 0.0])  # odpowiedzi, zgubione, suma, najwiecej
        if ms is None:
            x[1] += 1
        else:
            x[0] += 1
            x[2] += ms
            x[3] = max(x[3], ms)
    return {'nazwa': u['nazwa'], 'ip': u['ip'], 'godziny': g, 'od': od, 'do': teraz, 'krok': krok, 'pomiary': len(w), 'odpowiedzi': len(dobre),
            'srednia': round(sum(dobre) / len(dobre), 1) if dobre else None, 'min': min(dobre, default=None), 'max': max(dobre, default=None),
            'niedostepne': sum((p['do'] or teraz) - p['od'] for p in przerwy), 'przerwy': przerwy[::-1][:200],
            'punkty': [[od + n * krok + krok // 2, round(x[2] / x[0], 1) if x[0] else None, x[3] if x[0] else None,
                        round(100 * x[1] / (x[0] + x[1]))] for n, x in sorted(kosze.items())]}


def teraz(d):
    obudz.set()
    return 'Sprawdzam urządzenia.'


def rozmiar():
    w = 0
    for g, _, pl in os.walk(DANE):
        for p in pl:
            try:
                w += os.path.getsize(os.path.join(g, p))
            except OSError:
                pass
    return w


def najstarszy():
    b = baza()
    t = b.execute('SELECT MIN(t) FROM ping').fetchone()[0]
    b.close()
    return t


def polecenie(a, czas=15):
    try:
        return subprocess.run(a, capture_output=True, text=True, timeout=czas, env=dict(os.environ, LC_ALL='C.UTF-8')).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''


GET = {'/api/monitor': stan, '/api/siec-ustawienia': ustawienia}
POST = {'/api/monitor-zapisz': zapisz_urzadzenie, '/api/monitor-wiele': dodaj_wiele, '/api/monitor-co': czynnosc, '/api/monitor-teraz': teraz,
        '/api/monitor-statystyki': statystyki, '/api/vlany': ustaw_vlany, '/api/kategorie': ustaw_kategorie, '/api/wykrywanie': ustaw_nazwy}
