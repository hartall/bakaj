"""Ustawienia sieci dla panelu: lista kart, reczne IP albo DHCP (NetworkManager).

Zmiana niepotwierdzona w CZAS_S sekund jest cofana, takze po restarcie panelu.
"""
import ipaddress, os, subprocess, sys, threading, time
from bakaj.core.bledy import Blad  # stara nazwa siec.Blad, uzywa jej kino_ex
from bakaj.storage.jsony import wczytaj, zapisz

PLIK = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'siec-oczekuje.json')
CZAS_S = 180
POLA = ['ipv4.addresses', 'ipv4.gateway', 'ipv4.dns', 'ipv4.ignore-auto-dns', 'ipv4.method']
blokada = threading.RLock()
czeka = {}  # karta, uuid, stare, adres, koniec (zegar monotoniczny)
ostatnio = ''


def nmcli(*a, czas=60):
    try:
        r = subprocess.run(['nmcli', *a], capture_output=True, text=True, timeout=czas,
                           env=dict(os.environ, LC_ALL='C.UTF-8'))
    except (OSError, subprocess.TimeoutExpired):
        raise Blad('NetworkManager nie odpowiada.')
    if r.returncode:
        raise Blad('NetworkManager: ' + (r.stderr or r.stdout).strip()[:300])
    return r.stdout


def pola(tekst):
    w = {}
    for l in tekst.splitlines():
        k, _, v = l.partition(':')
        w.setdefault(k.split('[')[0], []).append(v.replace('\\:', ':'))
    return w


def fizyczna(k):
    return os.path.exists('/sys/class/net/%s/device' % k)


def ustawienia(uuid):
    w = pola(nmcli('-t', '-f', ','.join(POLA), 'connection', 'show', 'uuid', uuid))
    return {p: ''.join(w.get(p, [''])) for p in POLA}


def karty():
    wynik = []
    for k in sorted(os.listdir('/sys/class/net')):
        if not fizyczna(k):
            continue
        w = pola(nmcli('-t', '-f', 'GENERAL,IP4', 'device', 'show', k))
        jeden = lambda p: w.get(p, [''])[0]
        uuid = jeden('GENERAL.CON-UUID')
        u = ustawienia(uuid) if uuid else {}
        wynik.append({'karta': k, 'typ': {'ethernet': 'LAN', 'wifi': 'Wi-Fi'}.get(jeden('GENERAL.TYPE'), jeden('GENERAL.TYPE')),
                      'mac': jeden('GENERAL.HWADDR'), 'uuid': uuid, 'adresy': w.get('IP4.ADDRESS', []),
                      'brama': jeden('IP4.GATEWAY'), 'dns': w.get('IP4.DNS', []),
                      'tryb': {'auto': 'dhcp', 'manual': 'reczne'}.get(u.get('ipv4.method'), '')})
    return wynik


def stan():
    with blokada:
        c = dict(czeka)
    return {'karty': karty(), 'ostatnio': ostatnio, 'czeka': c and {
        'karta': c['karta'], 'adres': c['adres'], 'zostalo': max(0, int(c['koniec'] - time.monotonic()))}}


def sprawdz(d, k, wszystkie):
    """Zwraca nowe ustawienia i adres (pusty dla DHCP)."""
    if d.get('tryb') == 'dhcp':
        return dict(zip(POLA, ['', '', '', 'no', 'auto'])), ''
    if d.get('tryb') != 'reczne':
        raise Blad('Wybierz DHCP albo ręczne IP.')
    try:
        ip = ipaddress.IPv4Interface(str(d.get('adres', '')).strip())
    except ValueError:
        raise Blad('Podaj adres z maską, np. 192.168.0.35/24.')
    if not 8 <= ip.network.prefixlen <= 30 or not ip.ip.is_private or ip.ip.is_loopback or ip.ip.is_link_local:
        raise Blad('Podaj adres z sieci domowej z maską, np. 192.168.0.35/24.')
    if ip.ip in (ip.network.network_address, ip.network.broadcast_address):
        raise Blad('Tego adresu nie można przypisać urządzeniu.')
    try:
        brama = ipaddress.IPv4Address(str(d.get('brama', '')).strip())
        dns = [str(ipaddress.IPv4Address(x)) for x in str(d.get('dns', '')).replace(',', ' ').split()]
    except ValueError:
        raise Blad('Brama lub DNS nie jest prawidłowym adresem IP.')
    if brama not in ip.network or brama == ip.ip:
        raise Blad('Brama musi być innym adresem z tej samej sieci.')
    if not 1 <= len(dns) <= 3:
        raise Blad('Podaj od jednego do trzech serwerów DNS.')
    for x in wszystkie:
        if x['karta'] != k['karta'] and str(ip.ip) in [a.split('/')[0] for a in x['adresy']]:
            raise Blad('Adres %s ma już karta %s (%s). Najpierw zmień go tam.' % (ip.ip, x['karta'], x['typ']))
    if str(ip.ip) not in [a.split('/')[0] for a in k['adresy']]:
        if not subprocess.run(['ping', '-c', '2', '-W', '1', str(ip.ip)], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL).returncode:
            raise Blad('Adres %s jest już zajęty przez inne urządzenie.' % ip.ip)
    return dict(zip(POLA, [str(ip), str(brama), ','.join(dns), 'no', 'manual'])), str(ip.ip)


def wgraj(uuid, u, karta):
    nmcli('connection', 'modify', 'uuid', uuid, *[x for p in POLA for x in (p, u[p])])
    nmcli('-w', '45', 'connection', 'up', 'uuid', uuid, 'ifname', karta)


def zmien(d):
    global ostatnio
    with blokada:
        if czeka:
            raise Blad('Najpierw potwierdź albo cofnij poprzednią zmianę.')
        wszystkie = karty()
        k = next((x for x in wszystkie if x['karta'] == d.get('karta')), None)
        if not k or not k['uuid']:
            raise Blad('Ta karta nie jest teraz połączona.')
        nowe, adres = sprawdz(d, k, wszystkie)
        c = {'karta': k['karta'], 'uuid': k['uuid'], 'stare': ustawienia(k['uuid']), 'adres': adres}
        zapisz(PLIK, c)  # przed zmiana, zeby dalo sie ja cofnac po awarii
        czeka.update(c, koniec=time.monotonic() + CZAS_S)
        ostatnio = ''
    threading.Thread(target=wykonaj, args=(c, nowe), daemon=True).start()
    return 'Zmieniam ustawienia. Potwierdź je w ciągu 3 minut, inaczej wrócą poprzednie.'


def wykonaj(c, nowe):
    time.sleep(1)  # odpowiedz musi zdazyc dojsc do przegladarki
    with blokada:
        if czeka.get('uuid') != c['uuid']:
            return
        try:
            wgraj(c['uuid'], nowe, c['karta'])
        except Exception as e:
            print('siec: %s' % e, file=sys.stderr, flush=True)
            cofnij('Nie udało się zastosować zmiany, wróciły poprzednie ustawienia. ')


def potwierdz():
    global ostatnio
    with blokada:
        if not czeka:
            raise Blad('Nie ma zmiany do potwierdzenia. Mogła już zostać cofnięta.')
        os.remove(PLIK)
        czeka.clear()
        ostatnio = ''
    return 'Potwierdzone. Ustawienia zostają na stałe.'


def cofnij(opis='Przywrócono poprzednie ustawienia sieci.'):
    global ostatnio
    with blokada:
        if not czeka:
            raise Blad('Nie ma zmiany do cofnięcia.')
        try:
            wgraj(czeka['uuid'], czeka['stare'], czeka['karta'])
        except Blad:
            czeka['koniec'] = time.monotonic() + 15  # pilnuj() sprobuje ponownie
            raise
        os.remove(PLIK)
        czeka.clear()
        ostatnio = opis
    return opis


def pilnuj():
    c = wczytaj(PLIK, {})
    if c:  # panel zatrzymal sie przed potwierdzeniem
        with blokada:
            czeka.update(c, koniec=time.monotonic())
    while True:
        try:
            with blokada:
                if czeka and time.monotonic() >= czeka['koniec']:
                    cofnij('Zmiana nie została potwierdzona, wróciły poprzednie ustawienia sieci.')
        except Exception as e:
            print('siec: %s' % e, file=sys.stderr, flush=True)
        time.sleep(2)
