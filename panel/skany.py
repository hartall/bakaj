"""Monitoring sieci: pelny skan i podatnosci (porty). Wzorem SONAR 2.40.1."""
import concurrent.futures, errno, html, ipaddress, json, os, re, resource, select, socket, struct, sys, time, urllib.request
import alerty, monitor, narzedzia, siec
from bakaj.core import dns
from bakaj.core.bledy import Blad
from bakaj.core.polaczenia import lokalne
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony
from monitor import blok, czysty_mac, konfig, prywatny, tekst

SKANY, PODATNOSCI = os.path.join(DANE, 'skany'), os.path.join(DANE, 'podatnosci')
ZAAKCEPTOWANE = os.path.join(DANE, 'zaakceptowane.json')
ILE_SKANOW, ILE_PODATNOSCI, MAX_ADRESOW = 100, 30, 4096
for _d in (SKANY, PODATNOSCI):
    os.makedirs(_d, mode=0o700, exist_ok=True)
_h = resource.getrlimit(resource.RLIMIT_NOFILE)[1]
resource.setrlimit(resource.RLIMIT_NOFILE, (4096 if _h == resource.RLIM_INFINITY else min(4096, _h), _h))

POPULARNE = [20, 21, 22, 23, 25, 53, 80, 81, 88, 110, 111, 119, 135, 139, 143, 179, 389, 443, 445, 465, 515, 548, 554, 587, 623, 631, 636, 873, 902,
             989, 990, 993, 995, 1025, 1080, 1194, 1400, 1433, 1521, 1720, 1723, 1883, 2000, 2049, 2082, 2083, 2222, 2375, 2376, 3000, 3128, 3260,
             3268, 3306, 3389, 3690, 4000, 4433, 4443, 4444, 4786, 5000, 5001, 5060, 5061, 5222, 5432, 5555, 5631, 5666, 5672, 5900, 5901, 5938,
             5985, 5986, 6000, 6379, 6443, 6667, 6789, 6881, 7000, 7001, 7070, 7443, 7547, 7878, 8000, 8006, 8008, 8009, 8010, 8080, 8081, 8088,
             8090, 8096, 8123, 8291, 8443, 8444, 8843, 8880, 8883, 8888, 8920, 8989, 9000, 9090, 9091, 9100, 9117, 9200, 9443, 9999, 10000, 10001,
             10050, 10051, 10443, 11211, 27017, 32400, 49152]
TLS = {443, 465, 636, 989, 990, 993, 995, 2083, 2376, 4433, 4443, 5061, 5986, 6443, 7443, 8006, 8443, 8444, 8843, 8883, 8920, 9443, 10443}
WWW = {80, 81, 591, 2082, 3000, 5000, 5985, 7070, 7547, 7878, 8000, 8008, 8010, 8080, 8081, 8088, 8090, 8096, 8123, 8880, 8888, 8989, 9000, 9090,
       9091, 9117, 9200, 10000, 32400}
WYS, SRE, NIS, INF = 'wysokie', 'srednie', 'niskie', 'info'
BAZA_DANYCH = 'Baza danych dostępna z sieci: cel zgadywania haseł i kradzieży danych.', 'Wpuszczaj tylko serwery, które jej potrzebują.'
RYZYKO = {}
for _p, _r in (
        ([21], (WYS, 'FTP', 'Wysyła loginy, hasła i pliki bez szyfrowania, często wpuszcza bez hasła.', 'Wyłącz FTP albo użyj SFTP.')),
        ([23, 2323], (WYS, 'Telnet', 'Zdalne sterowanie bez szyfrowania. Hasło da się podsłuchać w sieci.', 'Wyłącz Telnet i użyj SSH.')),
        ([139], (WYS, 'NetBIOS / SMB', 'Stary protokół udostępniania Windows, używany przez robaki.', 'Wyłącz NetBIOS przez TCP/IP. Pliki powinny udostępniać tylko serwery.')),
        ([445], (WYS, 'SMB (udziały)', 'Główny cel ransomware (WannaCry). Powinien być otwarty tylko na serwerach plików.', 'Zamknij tam, gdzie nic nie udostępniasz. Nigdy nie wystawiaj do internetu.')),
        ([512, 513, 514], (WYS, 'rexec / rlogin / rsh', 'Bardzo stare zdalne polecenia bez szyfrowania.', 'Wyłącz te usługi.')),
        ([1433, 1434], (WYS, 'Microsoft SQL Server', *BAZA_DANYCH)), ([3306], (WYS, 'MySQL / MariaDB', *BAZA_DANYCH)),
        ([5432], (WYS, 'PostgreSQL', *BAZA_DANYCH)), ([1521], (WYS, 'Baza Oracle', *BAZA_DANYCH)), ([5984], (WYS, 'CouchDB', *BAZA_DANYCH)),
        ([27017, 27018], (WYS, 'MongoDB', 'Często domyślnie bez hasła. Dane można odczytać lub skasować.', 'Włącz logowanie i ogranicz dostęp.')),
        ([6379], (WYS, 'Redis', 'Zwykle bez hasła, pozwala przejąć serwer.', 'Ogranicz do samego serwera i ustaw hasło.')),
        ([9200, 9300], (WYS, 'Elasticsearch', 'Często bez logowania. Dane można odczytać lub skasować.', 'Włącz zabezpieczenia i ogranicz dostęp.')),
        ([11211], (WYS, 'Memcached', 'Bez logowania, bywa używany do ataków.', 'Ogranicz do samego serwera.')),
        ([2375], (WYS, 'Docker API (bez TLS)', 'Daje pełną kontrolę nad serwerem bez hasła.', 'Wyłącz API przez TCP albo użyj TLS.')),
        ([3389], (WYS, 'Pulpit zdalny (RDP)', 'Jedna z głównych dróg ransomware: zgadywanie haseł i luki.', 'Udostępniaj tylko przez VPN i ogranicz, kto może się łączyć.')),
        ([5900, 5901, 5902, 5903], (WYS, 'VNC', 'Zdalne sterowanie, często ze słabym hasłem i bez szyfrowania.', 'Wyłącz albo używaj tylko przez VPN.')),
        ([5631, 5632], (WYS, 'pcAnywhere', 'Porzucony program ze znanymi lukami.', 'Usuń go.')),
        ([4786], (WYS, 'Cisco Smart Install', 'Każdy może pobrać lub podmienić ustawienia switcha.', 'Wpisz na switchu „no vstack”.')),
        ([623], (WYS, 'IPMI / BMC', 'Zdalne zarządzanie serwerem, które ujawnia skróty haseł.', 'Przenieś do osobnego VLAN-u i zaktualizuj.')),
        ([6000, 6001], (WYS, 'X11', 'Pozwala podejrzeć ekran i klawiaturę.', 'Wyłącz nasłuchiwanie X11.')),
        ([1723], (WYS, 'VPN PPTP', 'Szyfrowanie PPTP jest złamane.', 'Zamień na WireGuard lub IKEv2.')),
        ([5555], (WYS, 'Debugowanie Androida (ADB)', 'Pełna kontrola nad urządzeniem bez hasła.', 'Wyłącz debugowanie przez sieć.')),
        ([80, 81, 591, 3000, 5000, 7000, 7070, 7878, 8000, 8008, 8080, 8081, 8088, 8090, 8096, 8123, 8888, 8989, 9000, 9090, 9091, 9117, 10000],
         (SRE, 'WWW bez szyfrowania', 'Hasło wpisane na takiej stronie da się podsłuchać w sieci.', 'Użyj HTTPS, jeśli urządzenie je ma, i zmień domyślne hasło.')),
        ([8880], (SRE, 'WWW (portal gościa)', 'Strona bez szyfrowania.', 'Użyj HTTPS (8843), gdy to możliwe.')),
        ([25], (SRE, 'SMTP (poczta)', 'Serwer poczty. Źle ustawiony rozsyła cudzy spam.', 'Wpuszczaj tylko własne urządzenia.')),
        ([110], (SRE, 'POP3', 'Poczta bez szyfrowania.', 'Użyj POP3S (995).')), ([143], (SRE, 'IMAP', 'Poczta bez szyfrowania.', 'Użyj IMAPS (993).')),
        ([389], (SRE, 'LDAP', 'Katalog użytkowników bez szyfrowania.', 'Użyj LDAPS (636).')),
        ([135], (SRE, 'Microsoft RPC', 'Zdalne zarządzanie Windows, używane do przechodzenia między komputerami.', 'Blokuj między VLAN-ami.')),
        ([111], (SRE, 'RPC bind', 'Pokazuje każdemu listę usług, np. NFS.', 'Zablokuj w zaporze.')),
        ([2049], (SRE, 'NFS', 'Udostępnianie plików, bywa otwarte dla wszystkich.', 'Ogranicz do wybranych urządzeń.')),
        ([873], (SRE, 'rsync', 'Synchronizacja plików, czasem bez hasła.', 'Włącz hasło.')),
        ([5985], (SRE, 'WinRM (HTTP)', 'Zdalne zarządzanie Windows bez TLS.', 'Użyj HTTPS (5986).')),
        ([5060], (SRE, 'SIP (telefonia)', 'Cel wyłudzeń połączeń i zgadywania haseł.', 'Wpuszczaj tylko operatora.')),
        ([1883], (SRE, 'MQTT', 'Wiadomości smart home bez szyfrowania, często bez hasła.', 'Ustaw hasło, najlepiej z TLS (8883).')),
        ([554, 8554], (SRE, 'RTSP (obraz z kamery)', 'Obraz bywa dostępny bez hasła.', 'Ustaw hasło i trzymaj kamery w osobnym VLAN-ie.')),
        ([1080, 3128, 8118], (SRE, 'Serwer proxy', 'Otwarte proxy pozwala wejść dalej do sieci.', 'Włącz logowanie albo wyłącz.')),
        ([7547], (SRE, 'TR-069 (zdalny dostęp operatora)', 'Operator zarządza przez to routerem. Miewało poważne luki.', 'Aktualizuj router i sprawdź, czy port nie jest widoczny z internetu.')),
        ([8291], (SRE, 'MikroTik Winbox', 'Zarządzanie routerem.', 'Wpuszczaj tylko z sieci zarządzania.')),
        ([2082], (SRE, 'cPanel (HTTP)', 'Panel hostingu bez szyfrowania.', 'Użyj 2083 (HTTPS).')),
        ([9100], (NIS, 'Drukowanie (JetDirect)', 'Każdy w sieci może wysłać wydruk.', 'Bez działania w sieci domowej.')),
        ([515], (NIS, 'Drukowanie (LPD)', 'Stary protokół bez logowania.', 'Wyłącz, jeśli nieużywany.')), ([631], (NIS, 'Drukowanie (IPP)', 'Usługa drukowania.', 'Aktualizuj drukarkę.')),
        ([22, 2222], (NIS, 'SSH', 'Szyfrowany zdalny dostęp. Bezpieczny z mocnym hasłem lub kluczem.', 'Używaj kluczy lub mocnych haseł.')),
        ([53], (NIS, 'DNS', 'Serwer nazw, normalny na routerze.', 'Sprawdź, czy nie odpowiada na pytania z internetu.')),
        ([88, 464, 3268, 3269], (NIS, 'Kerberos', 'Normalny na kontrolerze domeny.', 'Poza domeną Windows sprawdź, co to jest.')),
        ([5938], (NIS, 'TeamViewer', 'Program do zdalnego sterowania.', 'Sprawdź, czy ma tu być.')), ([10050, 10051], (NIS, 'Zabbix', 'Monitoring.', 'Wpuszczaj tylko serwer monitoringu.')),
        ([548], (NIS, 'AFP (udziały Apple)', 'Stare udostępnianie Apple.', 'Użyj SMB3.')), ([3260], (NIS, 'iSCSI', 'Dysk sieciowy.', 'Odizoluj i włącz hasło.')),
        ([902], (NIS, 'VMware ESXi', 'Zarządzanie serwerem.', 'Trzymaj w osobnej sieci.')), ([1720], (NIS, 'H.323 (wideo)', 'Połączenia wideo.', 'Ogranicz do znanych adresów.')),
        ([32400], (NIS, 'Plex', 'Serwer filmów.', 'Sprawdź, czy ma tu być.')), ([1400], (NIS, 'Sonos', 'Sterowanie głośnikiem.', 'Normalne dla głośników Sonos.')),
        ([8009], (NIS, 'Chromecast', 'Przesyłanie obrazu.', 'Normalne dla telewizorów i Chromecastów.')), ([6881], (NIS, 'BitTorrent', 'Wymiana plików.', 'Normalne dla serwera torrentów.')),
        ([1194], (INF, 'OpenVPN', 'Serwer VPN.', 'Aktualizuj.')),
        ([443, 2083, 4433, 4443, 5001, 6443, 7443, 8006, 8443, 8444, 8843, 8920, 9443, 10443], (INF, 'HTTPS (szyfrowane WWW)', 'Szyfrowana strona lub panel urządzenia.', 'Aktualizuj urządzenie i używaj mocnego hasła.')),
        ([993], (INF, 'IMAPS', 'Szyfrowana poczta.', 'Bez działania.')), ([995], (INF, 'POP3S', 'Szyfrowana poczta.', 'Bez działania.')),
        ([465, 587], (INF, 'Wysyłanie poczty', 'Poczta klientów.', 'Wymagaj logowania.')), ([636], (INF, 'LDAPS', 'Szyfrowany katalog.', 'Bez działania.')),
        ([5986], (INF, 'WinRM (HTTPS)', 'Szyfrowane zarządzanie Windows.', 'Ogranicz, kto może się łączyć.')), ([5061], (INF, 'SIP z TLS', 'Szyfrowana telefonia.', 'Wpuszczaj tylko operatora.')),
        ([8883], (INF, 'MQTT z TLS', 'Szyfrowany smart home.', 'Wymagaj hasła.')),):
    for _x in _p:
        RYZYKO[_x] = _r


def ocen(port, baner):
    b = baner or ''
    if b.startswith('SSH-1.') and not b.startswith('SSH-1.99'):
        r = (WYS, 'SSH (wersja 1)', 'Pierwsza wersja SSH jest złamana.', 'Zezwól tylko na SSH 2.')
    elif re.match(r'220.*FTP', b, re.I) and port != 21:
        r = (WYS, 'FTP', 'Serwer FTP na nietypowym porcie, logowanie bez szyfrowania.', 'Wyłącz albo użyj SFTP.')
    elif port in RYZYKO:
        r = RYZYKO[port]
    elif b.startswith('HTTP/'):
        r = (SRE, 'WWW bez szyfrowania', 'Strona bez szyfrowania na nietypowym porcie.', 'Sprawdź, co to za strona.')
    elif port >= 49152:
        r = (NIS, 'Port dynamiczny', 'Używany przez Windows albo program.', 'Sprawdź, który program go otworzył.')
    else:
        r = (NIS, narzedzia.opis_portu(port)['usluga'] or 'Nieznana usługa', 'Usługi nie ma na liście znanych.', 'Sprawdź, co to za program, i zamknij, jeśli jest zbędny.')
    return dict(zip(('poziom', 'usluga', 'czemu', 'rada'), r))


# ---------- co skanowac ----------
def karty():
    return [k for k in siec.karty() if k['adresy']]


def cele(zakresy, karta=''):
    """zakresy: [{od, do, vlan}]. od moze byc siecia, np. 192.168.0.0/24. Pusta lista = siec karty z brama."""
    k, wszystkie, vlany, wynik, opisy = konfig(), karty(), {}, [], []
    if karta and not any(x['karta'] == karta for x in wszystkie):
        raise Blad('Ta karta nie jest teraz połączona.')
    if not zakresy:
        x = next((x for x in wszystkie if x['karta'] == karta or (not karta and x['brama'])), None)
        if not x:
            raise Blad('Serwer nie jest połączony z żadną siecią z routerem.')
        i = ipaddress.ip_interface(x['adresy'][0])
        zakresy, karta = [{'od': '%s/%d' % (i.ip, max(22, i.network.prefixlen))}], x['karta']
    for z in zakresy[:20]:
        od, do = str(z.get('od') or '').strip(), str(z.get('do') or '').strip()
        try:
            if '/' in od:
                n = ipaddress.IPv4Network(od, strict=False)
                if n.num_addresses > MAX_ADRESOW + 2:
                    raise Blad('Najwyżej %d adresów naraz, czyli sieć /20.' % MAX_ADRESOW)
                l, opis = list(n.hosts()), str(n)
            else:
                a, b = ipaddress.IPv4Address(od), ipaddress.IPv4Address(do or od)
                if not 0 <= int(b) - int(a) < MAX_ADRESOW:
                    raise Blad('Koniec zakresu musi być po początku, najwyżej %d adresów naraz.' % MAX_ADRESOW)
                l, opis = [ipaddress.IPv4Address(x) for x in range(int(a), int(b) + 1)], str(a) if a == b else '%s–%s' % (a, b)
        except ValueError:
            raise Blad('Podaj adres lub sieć, np. 192.168.0.1 albo 192.168.0.0/24.')
        if not all(map(prywatny, (l[0], l[-1]))):
            raise Blad('Skanować można tylko sieć domową (adresy prywatne).')
        v = z.get('vlan')
        v = next((x['nr'] for x in k['vlany'] if str(x['nr']) == str(v)), None)
        opisy.append(opis + (' (VLAN %d)' % v if v else ''))
        for a in l:
            if str(a) not in vlany:
                vlany[str(a)] = v or monitor.vlan_adresu(str(a), k['vlany'])
                wynik.append(str(a))
    if len(wynik) > MAX_ADRESOW:
        raise Blad('Najwyżej %d adresów naraz.' % MAX_ADRESOW)
    return {'adresy': wynik, 'vlany': vlany, 'opis': ', '.join(opisy), 'karta': karta}


def zakresy_z_tekstu(t):
    w = []
    for p in re.split(r'[,;\n]+', str(t or '')):
        if p.strip():
            a, _, b = p.partition('-')
            w.append({'od': a.strip(), 'do': b.strip()})
    return w


# ---------- nazwy ----------
def serwery_dns():
    w = re.findall(r'(?m)^nameserver\s+([\d.]+)\s*$', narzedzia.czytaj('/etc/resolv.conf') or '')
    return w or [x for k in siec.karty() for x in k['dns'] if ':' not in x] or ['1.1.1.1']


def netbios(ip):
    q = struct.pack('>6H', 0x534e, 0, 1, 0, 0, 0) + b' ' + b''.join(bytes([65 + (x >> 4), 65 + (x & 15)]) for x in b'*' + bytes(15)) + struct.pack('>BHH', 0, 0x21, 1)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.settimeout(1.2)
            s.connect((ip, 137))
            s.send(q)
            b, zapas = s.recv(2048), ''
        for i in range(b[56]):
            n = b[57 + 18 * i:75 + 18 * i]
            nazwa = n[:15].decode('ascii', 'replace').strip('\0 ')
            if nazwa and n[15] == 0 and not n[16] & 0x80:
                return nazwa
            if nazwa and n[15] == 0x20:
                zapas = zapas or nazwa
        return zapas
    except (OSError, IndexError):
        return ''


def upnp(adresy, karta_ip):
    """Pyta cala siec (SSDP), potem czyta opis z urzadzen, ktore odpowiedzialy. Adres opisu musi byc na tym samym urzadzeniu."""
    chce, gdzie, wynik = set(adresy), {}, {}
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            if karta_ip:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(karta_ip))
                s.bind((karta_ip, 0))
            s.settimeout(0.3)
            for st, cel in [('ssdp:all', '239.255.255.250'), ('upnp:rootdevice', '239.255.255.250')] + [('upnp:rootdevice', a) for a in adresy]:
                try:
                    s.sendto(('M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: "ssdp:discover"\r\nMX: 2\r\nST: %s\r\n\r\n' % st).encode(), (cel, 1900))
                except OSError:
                    pass
            koniec = time.monotonic() + 2.8
            while time.monotonic() < koniec:
                try:
                    d, (ip, _) = s.recvfrom(4096)
                except OSError:
                    continue
                m = re.search(rb'(?im)^location:\s*(http://([\d.]+)(?::\d+)?/\S*)', d)
                if m and ip in chce and m[2].decode() == ip:
                    gdzie.setdefault(ip, m[1].decode())
    except OSError:
        return {}
    o = lokalne()

    def opis(ip):
        try:
            with o.open(gdzie[ip], timeout=2.5) as r:
                x = r.read(65536).decode('utf-8', 'replace')
        except (OSError, ValueError):
            return
        t = lambda n: html.unescape((re.search('<%s[^>]*>\\s*([^<]*?)\\s*</%s>' % (n, n), x, re.I) or ['', ''])[1])[:100]
        if t('friendlyName') or t('modelName'):
            wynik[ip] = {'nazwa': t('friendlyName'), 'producent': t('manufacturer'), 'model': ' '.join(filter(None, (t('modelName'), t('modelNumber'))))}
    with concurrent.futures.ThreadPoolExecutor(16) as p:
        list(p.map(opis, gdzie))
    return wynik


# ---------- wykrywanie ----------
class Przerwane(Exception):
    pass


def czy_stop(z):
    if z.get('stop'):
        raise Przerwane()


def sasiedzi():
    try:
        return {n['dst']: n for n in json.loads(narzedzia.polecenie(['ip', '-4', '-j', 'neigh', 'show']) or '[]') if n.get('lladdr')}
    except ValueError:
        return {}


def wykryj(z, c, udzial=1.0):
    """Ping, tablica ARP, nazwy. Zwraca wiersze i dopisuje je na biezaco do z['wynik']."""
    adresy, ustaw = c['adresy'], konfig()['nazwy']
    wszystkie = karty()
    moje = {a.split('/')[0]: k for k in wszystkie for a in k['adresy']}
    bramy = {k['brama'] for k in wszystkie}
    ping, chce = {}, set(adresy)
    z.update(etap='Szukam urządzeń: ' + c['opis'], razem=len(adresy), sprawdzone=0, znalezione=0)
    with concurrent.futures.ThreadPoolExecutor(96) as p:
        def jeden(a):
            if z.get('stop'):
                return
            w = monitor.ping(a, 1.0, karta=None if a in moje else c['karta'] or None)
            if not w['ok'] and not z.get('stop'):
                w = monitor.ping(a, 1.0, karta=None if a in moje else c['karta'] or None)
            if w['ok']:
                ping[a] = w['ms']
                z['znalezione'] = len(ping)
        for i, _ in enumerate(p.map(jeden, adresy)):
            z['sprawdzone'] = i + 1
            z['postep'] = udzial * 0.6 * (i + 1) / len(adresy)
    czy_stop(z)
    # urzadzenia, ktore blokuja ping, i tak odpowiadaja na ARP. Po pingu sprawdzany wpis przechodzi w REACHABLE albo znika.
    for _ in range(8):
        s = sasiedzi()
        if not any(set(n['state']) & {'DELAY', 'PROBE'} for a, n in s.items() if a in chce):
            break
        time.sleep(1)
    zywe = set(ping) | {a for a, n in s.items() if a in chce and set(n['state']) & {'REACHABLE', 'STALE', 'DELAY', 'PROBE'}} | (set(moje) & chce)
    lista = sorted(zywe, key=ipaddress.ip_address)
    z.update(etap='Sprawdzam nazwy (%d urządzeń)' % len(lista), znalezione=len(lista), postep=udzial * 0.7)
    czy_stop(z)
    with concurrent.futures.ThreadPoolExecutor(48) as p:
        f = {}
        if ustaw['dns']:
            serwery = serwery_dns()
            f['dns'] = p.map(lambda a: dns.nazwa_wstecz(a, serwery), lista)
        if ustaw['netbios']:
            f['netbios'] = p.map(netbios, lista)
        if ustaw['mdns']:
            f['mdns'] = p.map(lambda a: re.sub(r'\.local$', '', narzedzia.nazwa_mdns(a)), lista)
        maki = {a: czysty_mac(moje[a]['mac'] if a in moje else s.get(a, {}).get('lladdr')) for a in lista}
        prod = dict(zip(lista, p.map(lambda a: narzedzia.producent(maki[a]) if ustaw['producent'] and maki[a] else '', lista)))
        up = p.submit(upnp, lista, next((a for a, k in moje.items() if k['karta'] == c['karta']), None)) if ustaw['upnp'] else None
        nazwy = {n: dict(zip(lista, w)) for n, w in f.items()}
        up = up.result() if up else {}
    nazwy['upnp'] = {a: x['nazwa'] for a, x in up.items()}
    czy_stop(z)
    wynik = []
    for a in lista:
        n = {k: re.sub(r'[\x00-\x1f]', '', nazwy[k].get(a) or '')[:100] for k in ('dns', 'netbios', 'mdns', 'upnp') if nazwy.get(k)}
        if a in moje:
            n = {'serwer': socket.gethostname()}
        zr = next((k for k in n if n[k]), '')
        wynik.append({'ip': a, 'nazwa': n.get(zr, ''), 'zrodlo': zr, 'nazwy': {k: v for k, v in n.items() if v}, 'mac': maki[a],
                      'producent': prod[a] or up.get(a, {}).get('producent', ''), 'model': up.get(a, {}).get('model', ''),
                      'ping': a in ping, 'ms': ping.get(a),
                      'ja': a in moje, 'brama': a in bramy, 'vlan': c['vlany'][a]})
    z['postep'] = udzial * 0.95
    return wynik


# ---------- zapisane skany ----------
ID = re.compile(r'\d{8}-\d{6}')


def pliki(folder):
    return sorted((n for n in os.listdir(folder) if re.fullmatch(r'\d{8}-\d{6}\.json', n)), reverse=True)


def zapisz_wynik(folder, w, ile):
    jsony.zapisz(os.path.join(folder, w['id'] + '.json'), w)
    for n in pliki(folder)[ile:]:
        os.remove(os.path.join(folder, n))


def czytaj(folder, i):
    if not ID.fullmatch(str(i)):
        raise Blad('Nie ma takiego skanu.')
    try:
        return jsony.wczytaj(os.path.join(folder, i + '.json'))
    except (OSError, ValueError):
        raise Blad('Nie ma już tego skanu.')


def klucz(u):
    return u['mac'] or u['ip']


def znane():
    """Urzadzenia od ostatniego pelnego skanu (razem z nim): klucz -> ostatni adres. None, gdy nie bylo pelnego."""
    w = {}
    for n in pliki(SKANY):
        s = czytaj(SKANY, n[:-5])
        for u in s['urzadzenia']:
            w.setdefault(klucz(u), u['ip'])
        if s['tryb'] == 'pelny':
            return w


def skan(z, c):
    z.update(rodzaj='pelny', opis=c['opis'], start=int(time.time()))
    poprzednie = znane()
    try:
        l = wykryj(z, c)
    except Przerwane:
        z.update(etap='Zatrzymano', przerwano=True)
        return
    if poprzednie is not None:
        for u in l:
            stary = poprzednie.get(klucz(u))
            u['nowe'] = stary is None and not u['ja']
            u['poprz_ip'] = stary if stary and stary != u['ip'] and not u['ja'] else ''
    w = {'id': time.strftime('%Y%m%d-%H%M%S'), 'tryb': 'pelny', 'opis': c['opis'], 'start': z['start'], 'koniec': int(time.time()), 'urzadzenia': l}
    zapisz_wynik(SKANY, w, ILE_SKANOW)
    z.update(etap='Gotowe', postep=1.0, wynik=w['id'])
    return w


def wolne():
    if narzedzia.zadania.get('siecskan', {}).get('trwa'):
        raise Blad('Trwa już inny skan. Poczekaj, aż się skończy, albo go zatrzymaj.')


def start_skan(d):
    wolne()
    c = cele(d.get('zakresy') or [], str(d.get('karta') or ''))
    return narzedzia.start('siecskan', skan, c)


def zatrzymaj(d):
    z = narzedzia.zadania.get('siecskan')
    if z and z['trwa']:
        z['stop'] = True
        z['etap'] = 'Zatrzymuję'
    return 'Zatrzymuję skan.'


def stan():
    z = narzedzia.zadania.get('siecskan')
    skany, pod = [], []
    for n in pliki(SKANY):
        s = czytaj(SKANY, n[:-5])
        skany.append({'id': s['id'], 'tryb': s['tryb'], 'opis': s['opis'], 'start': s['start'], 'koniec': s['koniec'], 'ile': len(s['urzadzenia']),
                      'nowe': sum(1 for u in s['urzadzenia'] if u.get('nowe') or u.get('poprz_ip'))})
    for n in pliki(PODATNOSCI):
        s = czytaj(PODATNOSCI, n[:-5])
        pod.append({k: s[k] for k in ('id', 'opis', 'porty', 'start', 'koniec', 'stan')} | {'ile': len(s['urzadzenia']), 'otwarte': sum(len(u['otwarte']) for u in s['urzadzenia'])})
    return {'praca': z, 'skany': skany, 'podatnosci': pod, 'vlany': konfig()['vlany'],
            'karty': [{'karta': k['karta'], 'typ': k['typ'], 'siec': str(ipaddress.ip_interface(k['adresy'][0]).network), 'brama': bool(k['brama'])} for k in karty()]}


def praca():
    return {'praca': narzedzia.zadania.get('siecskan')}


def otworz(d):
    w = czytaj(SKANY, d.get('id'))
    m = {k: u['nazwa'] for u in monitor.urzadzenia() for k in (u['ip'], u['mac']) if k}
    for u in w['urzadzenia']:
        u['monitor'] = m.get(u['mac']) or m.get(u['ip'], '')
    return w


def usun(d):
    folder = PODATNOSCI if d.get('rodzaj') == 'podatnosci' else SKANY
    czytaj(folder, d.get('id'))
    os.remove(os.path.join(folder, d['id'] + '.json'))
    return 'Usunięto zapisany skan.'


# ---------- porty ----------
def lista_portow(tryb, wlasne=''):
    if tryb == 'popularne':
        return POPULARNE, 'popularne porty'
    if tryb == 'tysiac':
        return sorted(set(range(1, 1025)) | set(POPULARNE)), 'porty 1–1024 i popularne'
    if tryb == 'wszystkie':
        return list(range(1, 65536)), 'wszystkie porty'
    if tryb == 'wlasne':
        return narzedzia.zakres(str(wlasne)), 'porty ' + tekst(wlasne, 200, 'Porty')
    raise Blad('Wybierz, które porty sprawdzić.')


def skan_portow(ip, porty, czas, h, z, naraz=200):
    ep, czeka, otwarte, i = select.epoll(), {}, [], 0
    try:
        while (i < len(porty) or czeka) and not z.get('stop'):
            while i < len(porty) and len(czeka) < naraz:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.setblocking(False)
                try:
                    e = s.connect_ex((ip, porty[i]))
                except OSError:
                    e = errno.EIO
                if e == errno.EINPROGRESS:
                    ep.register(s.fileno(), select.EPOLLOUT)
                    czeka[s.fileno()] = (s, porty[i], time.monotonic() + czas)
                else:
                    if not e:
                        otwarte.append(porty[i])
                    s.close()
                i += 1
            for fd, _ in ep.poll(0.1):
                s, port, _ = czeka.pop(fd)
                if not s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
                    otwarte.append(port)
                ep.unregister(fd)
                s.close()
            teraz = time.monotonic()
            for fd in [fd for fd, x in czeka.items() if x[2] < teraz]:
                ep.unregister(fd)
                czeka.pop(fd)[0].close()
            h.update(zrobione=i - len(czeka), znalezione=len(otwarte))
    finally:
        for s, _, _ in czeka.values():
            s.close()
        ep.close()
    return sorted(otwarte)


def baner(ip, port, www=False):
    if port in TLS:
        return ''
    www = www or port in WWW
    try:
        with socket.create_connection((ip, port), 1.5) as s:
            s.settimeout(1.5)
            if www:
                s.sendall(b'HEAD / HTTP/1.0\r\nHost: %s\r\nUser-Agent: Panel\r\n\r\n' % ip.encode())
            t = s.recv(1024).decode('latin-1')
    except OSError:
        return ''
    l = t.split('\n')
    if t.startswith('HTTP/'):
        serwer = next((x[7:].strip() for x in l if x.lower().startswith('server:')), '')
        l[0] += ' - ' + serwer if serwer else ''
    return re.sub(r'[^ -~]', '', l[0]).strip()[:120]


def podatnosci(z, c, porty, opis, czas):
    z.update(rodzaj='podatnosci', opis=c['opis'], start=int(time.time()), urzadzenia=[], porty=opis)
    stan_ = 'gotowy'
    try:
        l = wykryj(z, c, 0.1)
    except Przerwane:
        z.update(etap='Zatrzymano', przerwano=True)
        return
    mon = {k: u['nazwa'] for u in monitor.urzadzenia() for k in (u['ip'], u['mac']) if k}
    hosty = [dict({k: u[k] for k in ('ip', 'nazwa', 'mac', 'producent', 'ja', 'vlan')}, monitor=mon.get(u['mac']) or mon.get(u['ip'], ''),
                  stan='czeka', zrobione=0, razem=len(porty), znalezione=0, otwarte=[]) for u in l]
    z.update(urzadzenia=hosty, etap='Sprawdzam porty (%d urządzeń, %s)' % (len(hosty), opis))

    def jeden(h):
        if z.get('stop'):
            h['stan'] = 'pominięty'
            return
        h['stan'], t0 = 'sprawdzam', time.monotonic()
        otw = skan_portow(h['ip'], porty, czas, h, z)
        if not z.get('stop'):
            with concurrent.futures.ThreadPoolExecutor(16) as q:
                h['otwarte'] = [{'port': p, 'baner': b or (baner(h['ip'], p, True) if p not in WWW | TLS else '')}
                                for p, b in zip(otw, q.map(lambda p: baner(h['ip'], p), otw))]
        else:
            h['otwarte'] = [{'port': p, 'baner': ''} for p in otw]
        h.update(stan='przerwany' if z.get('stop') else 'sprawdzony', znalezione=len(otw), sekundy=round(time.monotonic() - t0, 1))
    with concurrent.futures.ThreadPoolExecutor(4) as p:
        f = [p.submit(jeden, h) for h in hosty]
        while not all(x.done() for x in f):
            z['postep'] = 0.1 + 0.9 * sum(h['zrobione'] if h['stan'] != 'sprawdzony' else h['razem'] for h in hosty) / max(1, len(hosty) * len(porty))
            time.sleep(0.4)
        for x in f:
            x.result()
    if z.get('stop'):
        stan_, z['przerwano'] = 'przerwany', True
    w = {'id': time.strftime('%Y%m%d-%H%M%S'), 'stan': stan_, 'opis': c['opis'], 'porty': opis, 'start': z['start'], 'koniec': int(time.time()),
         'urzadzenia': [{k: v for k, v in h.items() if k not in ('zrobione', 'znalezione')} for h in hosty]}
    zapisz_wynik(PODATNOSCI, w, ILE_PODATNOSCI)
    alerty_portow(w, set(porty))
    z.update(etap='Zatrzymano' if z.get('stop') else 'Gotowe', postep=1.0, wynik=w['id'], urzadzenia=[])
    return raport(w)


def start_podatnosci(d):
    wolne()
    c = cele(d.get('zakresy') or [], str(d.get('karta') or ''))
    porty, opis = lista_portow(d.get('porty'), d.get('wlasne'))
    if len(porty) > 5000 and len(c['adresy']) > 256:
        raise Blad('Wszystkie porty sprawdzaj w mniejszej sieci, najwyżej 256 adresów naraz.')
    czas = d.get('czas') if d.get('czas') in (300, 500, 1000, 2000) else 500
    return narzedzia.start('siecskan', podatnosci, c, porty, opis, czas / 1000)


def zaakceptowane():
    return jsony.wczytaj(ZAAKCEPTOWANE, [])


def zgoda(lista, ip, mac, port):
    return next((a for a in lista if a['port'] == port and (a['ip'] == ip or mac and a['mac'] == mac)), None)


def raport(w):
    lista = zaakceptowane()
    w['licznik'] = dict.fromkeys((WYS, SRE, NIS, INF, 'zaakceptowane'), 0)
    for u in w['urzadzenia']:
        for o in u['otwarte']:
            o.update(ocen(o['port'], o['baner']))
            a = zgoda(lista, u['ip'], u['mac'], o['port'])
            o['zgoda'] = a and {k: a[k] for k in ('kto', 'aplikacja', 'powod', 'kiedy')}
            w['licznik']['zaakceptowane' if a else o['poziom']] += 1
    return w


def otworz_podatnosci(d):
    return raport(czytaj(PODATNOSCI, d.get('id')))


def klucz_portu(ip, port):
    return 'port|%s|%d' % (ip, port)


def alerty_portow(w, porty):
    """Nowy alert dla kazdego ryzykownego portu, jeden wspolny mail. Zamkniete porty koncza alert."""
    lista, nowe = zaakceptowane(), []
    poczta = alerty.mail_konfig().get('wl')
    with alerty.blok:
        for u in w['urzadzenia']:
            if u['stan'] != 'sprawdzony':
                continue
            sa, nazwa = set(), '%s (%s)' % (u['monitor'] or u['nazwa'] or 'Nieznane urządzenie', u['ip'])
            for o in u['otwarte']:
                r = ocen(o['port'], o['baner'])
                if r['poziom'] != WYS or zgoda(lista, u['ip'], u['mac'], o['port']):
                    continue
                k, t = klucz_portu(u['ip'], o['port']), '%s: otwarty port %d, %s' % (nazwa, o['port'], r['usluga'])
                sa.add(k)
                if k not in alerty.aktywne:
                    alerty.otworz(k, 'port', t, None, '', 'We wspólnym mailu ze skanu' if poczta else 'Wyłączony')
                    nowe.append(t)
            for k in [k for k in alerty.aktywne if k.startswith('port|%s|' % u['ip']) and k not in sa]:
                p = int(k.split('|')[2])
                if p in porty:
                    alerty.zamknij(k)
    if nowe:
        alerty.wyslij_potem('Skan podatności: nowe ryzykowne porty (%d)' % len(nowe), '\n'.join(nowe))


def akceptuj(d):
    port, ip = d.get('port'), str(d.get('ip') or '')
    try:
        ipaddress.IPv4Address(ip)
        assert isinstance(port, int) and 0 < port < 65536
    except (ValueError, AssertionError):
        raise Blad('Nieprawidłowy port.')
    mac = czysty_mac(d.get('mac'))
    with blok:
        l = [a for a in zaakceptowane() if not zgoda([a], ip, mac, port)]
        if d.get('cofnij') is not True:
            l.append({'ip': ip, 'mac': mac, 'port': port, 'kiedy': int(time.time()), 'kto': tekst(d.get('kto'), 60, 'Kto akceptuje', True),
                      'aplikacja': tekst(d.get('aplikacja'), 80, 'Program lub urządzenie', True), 'powod': tekst(d.get('powod'), 300, 'Powód', True)})
        jsony.zapisz(ZAAKCEPTOWANE, l)
    if d.get('cofnij') is True:
        return 'Cofnięto zgodę. Alert wróci przy następnym skanie, jeśli port będzie otwarty.'
    with alerty.blok:
        if klucz_portu(ip, port) in alerty.aktywne:
            alerty.zamknij(klucz_portu(ip, port))
    return 'Zaakceptowano ryzyko. Ten port nie będzie już zgłaszał alertów.'


def wyczysc():
    wolne()
    for f in (SKANY, PODATNOSCI):
        for n in pliki(f):
            os.remove(os.path.join(f, n))
    monitor.przytnij(0)


GET = {'/api/skany': stan, '/api/skan-praca': praca}
POST = {'/api/skan-start': start_skan, '/api/skan-stop': zatrzymaj, '/api/skan-otworz': otworz, '/api/skan-usun': usun,
        '/api/podatnosci-start': start_podatnosci, '/api/podatnosci-otworz': otworz_podatnosci, '/api/akceptuj': akceptuj}
