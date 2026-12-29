"""Nazwa urzadzenia z serwera DNS (wpis PTR)."""
import ipaddress, secrets, socket, struct, time


def _nazwa(b, i):
    """(nazwa, polozenie za nia). Nazwy w odpowiedzi moga wskazywac na wczesniejsze miejsce pakietu."""
    czesci, koniec, skoki = [], None, 0
    while True:
        n = b[i]
        if n >= 0xc0:
            koniec, i, skoki = koniec or i + 2, (n & 63) << 8 | b[i + 1], skoki + 1
            if skoki > 20:
                raise ValueError('petla')
        elif n:
            czesci.append(b[i + 1:i + 1 + n].decode('ascii', 'replace'))
            i += n + 1
        else:
            return '.'.join(czesci) or '.', koniec or i + 1


def _pytaj(serwer, nazwa, czas):
    nr = secrets.randbits(16)
    q = struct.pack('>6H', nr, 0x100, 1, 0, 0, 0) + b''.join(bytes([len(x)]) + x.encode('ascii') for x in nazwa.split('.')) + struct.pack('>BHH', 0, 12, 1)
    t0 = time.perf_counter()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.settimeout(czas)
        s.connect((serwer, 53))
        s.send(q)
        while True:
            b = s.recv(4096)
            if len(b) >= 12 and b[:2] == q[:2]:
                break
            if time.perf_counter() - t0 > czas:
                raise TimeoutError
    i = 12
    for _ in range(struct.unpack('>H', b[4:6])[0]):
        i = _nazwa(b, i)[1] + 4
    for _ in range(struct.unpack('>H', b[6:8])[0]):
        i = _nazwa(b, i)[1]
        typ, _, _, dl = struct.unpack('>HHIH', b[i:i + 10])
        i += 10
        if typ == 12:
            return _nazwa(b, i)[0]
        i += dl
    return ''


def nazwa_wstecz(ip, serwery, czas=1.5):
    for s in serwery[:2]:
        try:
            return _pytaj(s, ipaddress.ip_address(ip).reverse_pointer, czas)
        except (OSError, ValueError, IndexError, struct.error):
            pass
    return ''
