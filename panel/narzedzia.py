"""Pulpit, dostawca internetu, speed test, skaner sieci i portow, wspolny dziennik."""
import collections, concurrent.futures, ipaddress, json, os, re, shutil, socket, struct, subprocess, sys, threading, time
import siec
from codziennie import wczytaj, zapisz
from bakaj.core.bledy import Blad

TU = os.path.dirname(os.path.abspath(__file__))
WYNIKI = os.path.join(TU, 'speedtest.json')
POPULARNE = [21, 22, 23, 25, 53, 80, 81, 88, 110, 111, 135, 139, 143, 443, 445, 515, 548, 554, 587, 631, 993, 995,
             1400, 1883, 1900, 2049, 3000, 3074, 3306, 3389, 5000, 5001, 5357, 5432, 5900, 6379, 6881, 7000, 7878, 8000,
             8008, 8009, 8080, 8081, 8090, 8096, 8123, 8443, 8888, 8920, 8989, 9000, 9090, 9091, 9100, 9117, 32400, 49152]
USLUGI = {1400: 'Sonos', 1883: 'MQTT', 3389: 'Pulpit zdalny', 5357: 'Windows (WSD)', 5900: 'VNC', 6881: 'BitTorrent',
          7878: 'Radarr', 8008: 'Chromecast', 8009: 'Chromecast', 8080: 'WWW / qBittorrent', 8090: 'BAKAJ',
          8096: 'Jellyfin', 8123: 'Home Assistant', 8920: 'Jellyfin HTTPS', 8989: 'Sonarr', 9100: 'Drukarka',
          9117: 'Jackett', 32400: 'Plex', 445: 'SMB', 139: 'SMB (NetBIOS)', 554: 'RTSP (kamera)', 80: 'WWW', 443: 'WWW (HTTPS)'}


def polecenie(a, czas=15, wejscie=None):
    """Wyjscie polecenia albo '' przy bledzie."""
    try:
        return subprocess.run(a, input=wejscie, capture_output=True, text=not isinstance(wejscie, bytes), timeout=czas,
                              env=dict(os.environ, LC_ALL='C.UTF-8')).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ''


def czytaj(p):
    try:
        with open(p, encoding='utf-8', errors='replace') as f:
            return f.read().strip('\0\n ')
    except OSError:
        return ''


# ---------- pulpit ----------
cpu_blok = threading.Lock()
cpu_stan = {'t': 0.0, 'probka': None, 'wynik': 0.0}


def probka():
    l = [int(x) for x in czytaj('/proc/stat').split('\n')[0].split()[1:9]]
    return sum(l), l[3] + l[4]


def cpu():
    with cpu_blok:
        teraz = time.monotonic()
        if cpu_stan['probka'] and teraz - cpu_stan['t'] < 1:
            return cpu_stan['wynik']
        stara = cpu_stan['probka']
        if not stara or teraz - cpu_stan['t'] > 30:
            stara = probka()
            time.sleep(0.4)
        nowa = probka()
        razem = nowa[0] - stara[0]
        wynik = round(100 * (1 - (nowa[1] - stara[1]) / razem), 1) if razem > 0 else 0.0
        cpu_stan.update(t=time.monotonic(), probka=nowa, wynik=wynik)
        return wynik


def dyski():
    wynik = []

    def dodaj(x, model, usb):
        model, usb = (x.get('model') or model or '').strip(), usb or x.get('tran') == 'usb'
        for d in x.get('children') or []:
            dodaj(d, model, usb)
        if not x.get('fstype') or x['fstype'] == 'swap' or x['name'].startswith(('loop', 'zram')):
            return
        gdzie = next((m for m in x.get('mountpoints') or [] if m and m.startswith('/')), None)
        w = {'nazwa': x['name'], 'model': model, 'gdzie': gdzie, 'system': x['fstype'], 'usb': usb, 'razem': x['size'], 'wolne': None}
        if gdzie:
            try:
                u = shutil.disk_usage(gdzie)
                w.update(razem=u.total, wolne=u.free, uzyte=u.used)
            except OSError:
                pass
        wynik.append(w)
    try:
        lista = json.loads(polecenie(['lsblk', '-J', '-b', '-o', 'NAME,SIZE,FSTYPE,MODEL,TRAN,MOUNTPOINTS']))['blockdevices']
    except (ValueError, KeyError):
        lista = []
    for x in lista:
        dodaj(x, '', False)
    return wynik


def ram():
    m = {k: int(v.split()[0]) * 1024 for k, v in
         (l.split(':', 1) for l in czytaj('/proc/meminfo').split('\n') if ':' in l)}
    return {'razem': m['MemTotal'], 'uzyte': m['MemTotal'] - m['MemAvailable']}


def temperatura():
    t = czytaj('/sys/class/thermal/thermal_zone0/temp')
    return round(int(t) / 1000, 1) if t.isdigit() else None


historia = collections.deque(maxlen=60)  # 5 minut, co 5 sekund


odbiorcy = []  # funkcje, ktore dostaja kazdy pomiar (wykresy, alerty)


def probkuj():
    stara = probka()
    time.sleep(1)
    while True:
        try:
            r, nowa = ram(), probka()
            razem = nowa[0] - stara[0]
            c = round(100 * (1 - (nowa[1] - stara[1]) / razem), 1) if razem > 0 else 0.0
            stara = nowa
            pomiar = (c, round(100 * r['uzyte'] / r['razem'], 1), temperatura())
            historia.append(pomiar)
            for f in odbiorcy:
                try:
                    f(*pomiar)
                except Exception as e:
                    print('pomiar: %r' % e, file=sys.stderr, flush=True)
        except Exception as e:
            print('historia: %r' % e, file=sys.stderr, flush=True)
        time.sleep(5)


threading.Thread(target=probkuj, daemon=True).start()


def pulpit():
    h = list(historia)
    return {'nazwa': socket.gethostname(), 'model': czytaj('/proc/device-tree/model'), 'cpu': cpu(),
            'rdzenie': os.cpu_count(), 'obciazenie': round(os.getloadavg()[0], 2), 'temp': temperatura(), 'ram': ram(),
            'dziala': int(float(czytaj('/proc/uptime').split()[0])), 'dyski': dyski(),
            'historia': {'cpu': [x[0] for x in h], 'ram': [x[1] for x in h], 'temp': [x[2] for x in h if x[2] is not None]}}


def karta_z_ip(nazwa):
    for k in siec.karty():
        if k['karta'] == nazwa and k['adresy']:
            return k
    raise Blad('Ta karta nie jest teraz połączona.')


isp_pamiec = {}


def isp():
    """Publiczny adres i dostawca kazdej polaczonej karty (ipinfo.io), pamietane przez godzine."""
    wynik = []
    for k in siec.karty():
        if not k['adresy']:
            continue
        klucz = (k['karta'], k['adresy'][0])
        t, d = isp_pamiec.get(klucz, (0, None))
        if not d or time.time() - t > 3600:
            try:
                j = json.loads(polecenie(['curl', '-4', '-s', '-m', '8', '--interface', k['karta'], 'https://ipinfo.io/json']))
                d = {'ip': str(j['ip']), 'isp': re.sub(r'^AS\d+ ', '', str(j.get('org') or 'Nieznany'))}
                isp_pamiec[klucz] = (time.time(), d)
            except (ValueError, KeyError, TypeError):
                d = {'ip': '', 'isp': ''}
        wynik.append(dict(d, karta=k['karta'], typ=k['typ']))
    return {'lacza': wynik}


# ---------- zadania w tle ----------
zadania = {}
zadania_blok = threading.Lock()


def start(nazwa, funkcja, *a):
    with zadania_blok:
        if zadania.get(nazwa, {}).get('trwa'):
            raise Blad('To zadanie już trwa.')
        z = zadania[nazwa] = {'trwa': True, 'etap': 'Uruchamiam', 'postep': 0.0, 'blad': '', 'wynik': None}

    def watek():
        try:
            funkcja(z, *a)
        except Blad as e:
            z['blad'] = str(e)
        except Exception as e:
            print('%s: %r' % (nazwa, e), file=sys.stderr, flush=True)
            z['blad'] = 'Nieoczekiwany błąd: %s' % type(e).__name__
        z['trwa'] = False
    threading.Thread(target=watek, daemon=True).start()
    return 'Uruchomiono.'


# ---------- speed test (serwery Cloudflare) ----------
CF = 'https://speed.cloudflare.com/'
CZAS_TESTU = 10


def start_speed(d):
    return start('speed', speed, karta_z_ip(d.get('karta')))


def speed(z, k):
    curl = ['curl', '-4', '-s', '-o', '/dev/null', '--interface', k['karta']]
    z.update(etap='Mierzę opóźnienie')
    czasy = []
    for _ in range(6):
        w = polecenie(curl + ['-m', '5', '-w', '%{time_namelookup} %{time_connect}', CF + '__down?bytes=0']).split()
        if len(w) == 2 and float(w[1]) > 0:
            czasy.append((float(w[1]) - float(w[0])) * 1000)
    if not czasy:
        raise Blad('Przez tę kartę nie ma połączenia z internetem.')

    def mierz(argumenty, pole, wejscie, od):
        t0 = time.monotonic()

        def pracownik(_):
            suma = 0
            while (zostalo := t0 + CZAS_TESTU - time.monotonic()) > 0.3:
                w = polecenie(curl + ['-m', '%.1f' % zostalo, '-w', '%{http_code} %{' + pole + '}'] + argumenty,
                              CZAS_TESTU + 5, wejscie)
                w = (w.decode() if isinstance(w, bytes) else w).split()
                if len(w) != 2 or w[0] not in ('200', '000', '100'):
                    break
                suma += int(w[1])
            return suma
        with concurrent.futures.ThreadPoolExecutor(4) as p:
            f = [p.submit(pracownik, i) for i in range(4)]
            while not all(x.done() for x in f):
                z['postep'] = min(od + 0.45, od + 0.45 * (time.monotonic() - t0) / CZAS_TESTU)
                time.sleep(0.3)
            bajty = sum(x.result() for x in f)
        if not bajty:
            raise Blad('Serwer testowy odmówił pomiaru. Spróbuj za kilka minut.')
        return round(bajty * 8 / (time.monotonic() - t0) / 1e6, 1)

    z.update(etap='Mierzę pobieranie', postep=0.1)
    w = {'czas': time.strftime('%Y-%m-%d %H:%M'), 'karta': k['karta'], 'typ': k['typ'], 'ping': round(min(czasy), 1)}
    w['pobieranie'] = mierz([CF + '__down?bytes=25000000'], 'size_download', None, 0.1)
    z.update(etap='Mierzę wysyłanie')
    w['wysylanie'] = mierz(['-H', 'Expect:', '--data-binary', '@-', CF + '__up'], 'size_upload', bytes(10_000_000), 0.55)
    zapisz(WYNIKI, ([w] + wczytaj(WYNIKI, []))[:10])
    z.update(wynik=w, etap='Gotowe', postep=1.0)


# ---------- skaner ----------
def siec_karty(k):
    s = ipaddress.IPv4Interface(k['adresy'][0])
    if s.network.num_addresses > 1024:
        raise Blad('Ta sieć jest za duża do skanowania (ponad 1024 adresy).')
    return s


def otwarty(cel):
    try:
        with socket.create_connection(cel, 0.7):
            return True
    except OSError:
        return False


def opis_portu(p):
    n = USLUGI.get(p)
    if not n:
        try:
            n = socket.getservbyport(p, 'tcp')
        except OSError:
            n = ''
    return {'port': p, 'usluga': n}


def nazwa_mdns(ip):
    """Pyta urzadzenie wprost (mDNS) o jego nazwe."""
    try:
        q = b''.join(bytes([len(c)]) + c for c in ip_ptr(ip)) + b'\0'
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(1)
            s.sendto(struct.pack('>6H', 0, 0, 1, 0, 0, 0) + q + struct.pack('>2H', 12, 0x8001), (ip, 5353))
            d, nadawca = s.recvfrom(4096)
        if nadawca[0] != ip:
            return ''
        i = d.find(b'\x00\x0c', 12 + (len(q) + 4 if struct.unpack('>H', d[4:6])[0] else 0))
        if i < 0:
            return ''
        i += 10  # typ, klasa, czas zycia, dlugosc
        cz = []
        while 0 < d[i] < 64 and len(cz) < 6:
            cz.append(d[i + 1:i + 1 + d[i]].decode('utf-8', 'replace'))
            i += 1 + d[i]
        return '.'.join(cz)
    except (OSError, IndexError, struct.error):
        return ''


def ip_ptr(ip):
    return [x.encode() for x in reversed(ip.split('.'))] + [b'in-addr', b'arpa']


def nazwa(ip):
    n = nazwa_mdns(ip)
    if n:
        return re.sub(r'\.local$', '', n)
    m = re.search(r'^\s+(\S+)\s+<00> -\s+(?!<GROUP>)', polecenie(['nmblookup', '-A', ip], 4), re.M)
    if m:
        return m[1]
    try:
        return socket.gethostbyaddr(ip)[0]
    except OSError:
        return ''


def producent(mac):
    m = re.search(r'^ID_OUI_FROM_DATABASE=(.*)$', polecenie(['systemd-hwdb', 'query', 'OUI:' + mac.replace(':', '').upper()], 5), re.M)
    if m:
        return m[1]
    return 'Adres losowy (telefon lub laptop)' if mac and int(mac[:2], 16) & 2 else ''


def start_skan(d):
    k = karta_z_ip(d.get('karta'))
    siec_karty(k)
    return start('skan', skan, k)


def skan(z, k):
    s = siec_karty(k)
    ja = str(s.ip)
    adresy = [str(a) for a in s.network.hosts()]
    z['etap'] = 'Szukam urządzeń w ' + str(s.network)
    zywe = {ja}
    with concurrent.futures.ThreadPoolExecutor(64) as p:
        f = {p.submit(subprocess.run, ['ping', '-c', '1', '-W', '1', '-I', k['karta'], a], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL): a for a in adresy if a != ja}
        for i, x in enumerate(concurrent.futures.as_completed(f)):
            if x.result().returncode == 0:
                zywe.add(f[x])
            z['postep'] = 0.4 * (i + 1) / len(f)
        # urzadzenia, ktore blokuja ping, i tak odpowiadaja na ARP
        try:
            sasiedzi = json.loads(polecenie(['ip', '-4', '-j', 'neigh', 'show', 'dev', k['karta']]) or '[]')
        except ValueError:
            sasiedzi = []
        maki = {ja: k['mac'].lower()}
        for n in sasiedzi:
            if n.get('lladdr') and ipaddress.ip_address(n['dst']) in s.network:
                maki[n['dst']] = n['lladdr']
                if set(n.get('state', [])) & {'REACHABLE', 'DELAY', 'PROBE'}:
                    zywe.add(n['dst'])
        lista = sorted(zywe, key=ipaddress.ip_address)
        z['etap'] = 'Sprawdzam nazwy i porty (%d urządzeń)' % len(lista)
        nazwy = dict(zip(lista, p.map(nazwa, lista)))
        z['postep'] = 0.6
        prod = dict(zip(lista, p.map(lambda a: producent(maki.get(a, '')), lista)))
    cele = [(a, q) for a in lista for q in POPULARNE]
    porty = {a: [] for a in lista}
    with concurrent.futures.ThreadPoolExecutor(200) as p:
        for i, (c, o) in enumerate(zip(cele, p.map(otwarty, cele))):
            if o:
                porty[c[0]].append(opis_portu(c[1]))
            z['postep'] = 0.6 + 0.4 * (i + 1) / len(cele)
    moje = {x.split('/')[0] for q in siec.karty() for x in q['adresy']}
    z.update(etap='Gotowe', postep=1.0, wynik={
        'siec': str(s.network), 'czas': time.strftime('%H:%M'), 'urzadzenia': [
            {'ip': a, 'nazwa': socket.gethostname() if a in moje else nazwy[a], 'mac': maki.get(a, '').upper(),
             'producent': prod[a], 'porty': porty[a], 'ja': a in moje, 'brama': a == k['brama']} for a in lista]})


def zakres(t):
    t = str(t).strip()
    if t == 'popularne':
        return POPULARNE
    w = set()
    for c in t.split(','):
        m = re.fullmatch(r'\s*(\d{1,5})\s*(?:-\s*(\d{1,5})\s*)?', c)
        a, b = (int(m[1]), int(m[2] or m[1])) if m else (0, 0)
        if not 1 <= a <= b <= 65535:
            raise Blad('Podaj porty jako liczby lub zakresy, np. 22,80,8000-9000.')
        w.update(range(a, b + 1))
    return sorted(w)


def start_porty(d):
    try:
        ip = ipaddress.IPv4Address(str(d.get('ip', '')).strip())
    except ValueError:
        raise Blad('Podaj prawidłowy adres IP.')
    if not any(ip in siec_karty(k).network for k in siec.karty() if k['adresy']):
        raise Blad('Skanować można tylko urządzenia w Twojej sieci domowej.')
    return start('porty', porty, str(ip), zakres(d.get('zakres')))


def porty(z, ip, lista):
    z['wynik'] = {'ip': ip, 'ile': len(lista), 'porty': []}
    with concurrent.futures.ThreadPoolExecutor(250) as p:
        for i in range(0, len(lista), 500):
            cz = lista[i:i + 500]
            z.update(etap='Porty %d–%d' % (cz[0], cz[-1]), postep=i / len(lista))
            z['wynik']['porty'] += [opis_portu(q) for q, o in zip(cz, p.map(otwarty, [(ip, q) for q in cz])) if o]
    z.update(etap='Gotowe', postep=1.0)


def start_smbsiec(d):
    k = karta_z_ip(d.get('karta'))
    siec_karty(k)
    return start('smbsiec', smbsiec, k)


def smbsiec(z, k):
    s = siec_karty(k)
    adresy = [str(a) for a in s.network.hosts()]
    z['etap'] = 'Szukam serwerów SMB w ' + str(s.network)

    def sprawdz(a):
        t = polecenie(['smbclient', '-N', '-g', '-L', '//' + a], 12)
        u = [l.split('|')[1] for l in t.splitlines() if l.startswith('Disk|')]
        return {'ip': a, 'nazwa': nazwa(a), 'udzialy': u, 'zamkniete': not re.search(r'^(Disk|IPC)\|', t, re.M)}
    with concurrent.futures.ThreadPoolExecutor(128) as p:
        serwery = [a for a, o in zip(adresy, p.map(otwarty, [(a, 445) for a in adresy])) if o]
        z.update(etap='Czytam udziały (%d serwerów)' % len(serwery), postep=0.5)
        wynik = list(p.map(sprawdz, serwery))
    z.update(etap='Gotowe', postep=1.0, wynik={'siec': str(s.network), 'serwery': wynik})


def stan_zadan():
    return {'zadania': zadania, 'wyniki': wczytaj(WYNIKI, [])}


# ---------- dziennik ----------
def linie(p, ile=5000):
    try:
        with open(p, 'rb') as f:
            f.seek(max(0, os.path.getsize(p) - 3000000))
            return f.read().decode('utf-8', 'replace').splitlines()[-ile:]
    except OSError:
        return []


def z_pliku(p, zrodlo):
    wynik, czas = [], ''
    for l in linie(p):
        m = re.match(r'\[?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d(?::\d\d)?)\]?\s*(.*)', l)
        if m:
            czas, l = m[1].replace('T', ' '), m[2]
        if l.strip():
            wynik.append({'czas': czas, 'zrodlo': zrodlo, 'tekst': l.strip(), 'zle': bool(re.search(r'BLAD|BŁĄD|Traceback|Error', l))})
    return wynik


def dziennik(*listy):
    return {'wpisy': sorted((w for l in listy for w in l), key=lambda w: w['czas'], reverse=True)[:8000]}
