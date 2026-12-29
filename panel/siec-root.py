#!/usr/bin/python3 -I
"""Pomocnik panelu mediow (root): pyta karty sieciowe o serwery DHCP. Nie przyjmuje zadnych danych i nie prosi o adres."""
import fcntl, json, os, secrets, select, socket, struct, sys, time

if sys.argv[1:] != ['dhcp']:
    sys.exit('uzycie: panel-siec dhcp')


def karty():
    for n in sorted(os.listdir('/sys/class/net')):
        if not os.path.exists('/sys/class/net/%s/device' % n):
            continue
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            r = struct.pack('256s', n.encode())
            try:
                ip = socket.inet_ntoa(fcntl.ioctl(s, 0x8915, r)[20:24])
                mac = fcntl.ioctl(s, 0x8927, r)[18:24]
            except OSError:
                continue
        yield n, ip, mac


def opcje(b):
    w, i = {}, 240
    while i < len(b) and b[i] != 255:
        if b[i] == 0:
            i += 1
            continue
        if i + 1 >= len(b):
            break
        w[b[i]] = b[i + 2:i + 2 + b[i + 1]]
        i += 2 + b[i + 1]
    return w


def ip4(x):
    return [socket.inet_ntoa(x[i:i + 4]) for i in range(0, len(x) - 3, 4)]


gniazda, serwery, uzyte = {}, {}, []
for nazwa, ip, mac in karty():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for o in (socket.SO_REUSEADDR, socket.SO_BROADCAST):
        s.setsockopt(socket.SOL_SOCKET, o, 1)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_BINDTODEVICE, nazwa.encode())
    try:
        s.bind(('', 68))
    except OSError:
        continue
    xid = secrets.token_bytes(4)
    p = struct.pack('>BBBB4sHH16s16s', 1, 1, 6, 0, xid, 0, 0x8000, bytes(16), mac + bytes(10)) + bytes(192)
    p += b'\x63\x82\x53\x63' + b'\x35\x01\x01' + b'\x37\x05\x01\x03\x06\x0f\x33' + b'\xff'
    p = p.ljust(300, b'\0')
    try:
        s.sendto(p, ('255.255.255.255', 67))
    except OSError:
        continue
    gniazda[s] = (nazwa, ip, xid, p)
    uzyte.append({'karta': nazwa, 'ip': ip})

start, ponowione = time.monotonic(), False
while gniazda and time.monotonic() - start < 6:
    if not ponowione and time.monotonic() - start > 2:
        ponowione = True
        for s, x in gniazda.items():
            try:
                s.sendto(x[3], ('255.255.255.255', 67))
            except OSError:
                pass
    for s in select.select(list(gniazda), [], [], 0.5)[0]:
        b, (skad, _) = s.recvfrom(4096)
        nazwa, ip, xid, _ = gniazda[s]
        if len(b) < 244 or b[0] != 2 or b[4:8] != xid or b[236:240] != b'\x63\x82\x53\x63':
            continue
        o = opcje(b)
        if o.get(53) != b'\x02':
            continue
        serwer = (ip4(o.get(54, b'')) or [skad])[0]
        serwery.setdefault((serwer, nazwa), {
            'serwer': serwer, 'karta': nazwa, 'propozycja': socket.inet_ntoa(b[16:20]), 'maska': (ip4(o.get(1, b'')) or [''])[0], 'brama': ', '.join(ip4(o.get(3, b''))),
            'dns': ', '.join(ip4(o.get(6, b''))), 'domena': o.get(15, b'').decode('ascii', 'replace').strip('\0')[:100],
            'czas': struct.unpack('>I', o[51])[0] if len(o.get(51, b'')) == 4 else None})
print(json.dumps({'karty': uzyte, 'serwery': list(serwery.values())}))
