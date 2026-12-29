#!/usr/bin/python3 -I
"""Pomocnik panelu mediow (root): zaszyfrowane dyski. Polecenie JSON na wejsciu, odpowiedz JSON na wyjsciu.

- rozpoznaj: czyta poczatki partycji i mowi, czym sa zaszyfrowane,
- odblokuj: otwiera partycje BitLocker kluczem odzyskiwania albo haslem, zawsze tylko do odczytu, w folderze /mnt/bitlocker-<nazwa>,
- zablokuj: zamyka partycje otwarta przez ten program.

Klucz przychodzi wejsciem i idzie wejsciem do cryptsetup, wiec nie widac go na liscie procesow. Nie jest nigdzie zapisywany.
Na zaszyfrowanym dysku nic nie jest zmieniane. Dysku systemowego nie da sie wybrac.
"""
import fcntl, glob, json, os, re, struct, subprocess, sys

SRODOWISKO = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8'}
BLOKADA = '/run/panel-szyfr.lock'
GDZIE = '/mnt'
NASZ = 'bakaj-'  # poczatek nazwy w /dev/mapper, po nim poznajemy swoje dyski
BLOKI = '/sys/block'
SYSTEMOWE = ('/', '/boot', '/boot/firmware', '/usr', '/var', '/home', '[SWAP]')
KOLUMNY = 'NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,MOUNTPOINTS,SERIAL,PTTYPE,PARTTYPE,START'
CORESTORAGE = '53746f72-6167-11aa-aa11-00306543ecac'
PROBKA = 65536


class Blad(Exception):
    pass


def program(*a, wejscie='', timeout=180):
    try:
        return subprocess.run(a, input=wejscie, capture_output=True, text=True, timeout=timeout, env=SRODOWISKO, cwd='/')
    except subprocess.TimeoutExpired:
        raise Blad('Polecenie „%s” trwało zbyt długo.' % a[0])
    except OSError:
        raise Blad('Na Raspberry Pi brakuje programu „%s”.' % a[0])


def uruchom(*a, **k):
    r = program(*a, **k)
    if r.returncode:
        raise Blad('%s: %s' % (a[0], ((r.stderr or r.stdout).strip().splitlines() or ['błąd'])[-1][-200:]))
    return r.stdout


def urzadzenia():
    return json.loads(uruchom('lsblk', '-J', '-b', '-o', KOLUMNY))['blockdevices']


def dyski(lista):
    return [d for d in lista if d['type'] == 'disk' and re.fullmatch(r'/dev/(sd[a-z]{1,2}|nvme\d+n\d+|mmcblk\d+)', d['path'])]


def czesci(d):
    return [c for c in d.get('children') or [] if c['type'] == 'part']


def punkty(x):
    return [m for m in x.get('mountpoints') or [] if m]


# ---------- rozpoznawanie ----------
def czytaj(p, gdzie, ile):
    try:
        with open(p, 'rb', buffering=0) as f:
            f.seek(gdzie)
            return f.read(ile) or b''
    except OSError:
        return b''


def losowe(b):
    """Czy bajty wygladaja na zaszyfrowane: test chi-kwadrat. Dla losowych danych wynik to okolo 255, dla zwyklych wielokrotnie wiecej."""
    if len(b) < PROBKA:
        return False
    ile = [0] * 256
    for x in b:
        ile[x] += 1
    sr = len(b) / 256
    return 140 < sum((x - sr) ** 2 for x in ile) / sr < 400


def apfs_szyfrowany(p):
    """Kontener APFS z FileVault ma zbior kluczy (nx_keylocker). Blok 0 bywa nieaktualny, dlatego liczy sie najnowsza kopia naglowka."""
    b = czytaj(p, 0, 4096)
    if b[32:36] != b'NXSB':
        return False
    blok, = struct.unpack_from('<I', b, 36)
    ile, = struct.unpack_from('<I', b, 104)
    baza, = struct.unpack_from('<Q', b, 112)
    najnowszy = b
    if blok in (4096, 8192, 16384, 32768, 65536) and ile <= 4096 and baza < 1 << 48:  # inaczej ulozone sa tylko bardzo pociete dyski
        for n in range(ile):
            x = czytaj(p, (baza + n) * blok, 4096)
            if len(x) == 4096 and x[32:36] == b'NXSB' and x[72:88] == b[72:88] and struct.unpack_from('<Q', x, 16) > struct.unpack_from('<Q', najnowszy, 16):
                najnowszy = x
    return struct.unpack_from('<Q', najnowszy, 1296)[0] > 0


def szyfr(x, start_dysku=b''):
    """[rodzaj, czy na pewno] albo None. start_dysku: poczatek calego dysku z programem rozruchowym."""
    fs = x.get('fstype') or ''
    if fs == 'BitLocker':
        return ['bitlocker', True]
    if fs == 'crypto_LUKS':
        return ['luks', True]
    if fs == 'apfs':
        return ['filevault', True] if apfs_szyfrowany(x['path']) else None
    if (x.get('parttype') or '').lower() == CORESTORAGE:
        return ['filevault', False]  # starsze komputery Mac; tak samo wyglada dysk Fusion bez szyfrowania
    if fs or x.get('children') or punkty(x) or x['type'] == 'disk' and x.get('pttype'):
        return None
    b = czytaj(x['path'], 0, PROBKA)
    if b'PGPGUARD' in b[:512]:
        return ['pgp', True]
    # Od 1 MB wszystko musi wygladac losowo, inaczej to zwykle nieznane dane
    if not losowe(b) or not losowe(czytaj(x['path'], 1 << 20, PROBKA)):
        return None
    if b'PGPGUARD' in start_dysku[:512]:
        return ['pgp', True]
    # VeraCrypt celowo nie zostawia zadnego znaku; pewnosc daje tylko jego program rozruchowy
    return ['veracrypt', b'VeraCrypt' in start_dysku or b'TrueCrypt' in start_dysku]


def rozpoznaj():
    sprzataj()
    w = {}
    for d in dyski(urzadzenia()):
        start = czytaj(d['path'], 0, 32768)
        for x in [d, *czesci(d)]:
            s = szyfr(x, start if x is not d else b'')
            if s:
                w[x['path']] = s
    return {'ok': 'Gotowe.', 'szyfry': w}


# ---------- otwieranie ----------
def wybrana(o, op):
    """Partycja albo caly dysk bez partycji (start 0), o ile to wciaz ten sam dysk."""
    o, op = o if isinstance(o, dict) else {}, op if isinstance(op, dict) else {}
    for d in dyski(urzadzenia()):
        if d['path'] == o.get('sciezka') and (d.get('serial') or '') == (o.get('serial') or '') and d['size'] == o.get('rozmiar'):
            stos, wszystko = [d], []
            while stos:
                x = stos.pop()
                wszystko.append(x)
                stos += x.get('children') or []
            if any(m in SYSTEMOWE for x in wszystko for m in punkty(x)):
                raise Blad('To dysk systemowy, nie można go tu otwierać.')
            for c in czesci(d) or [d]:
                if (c.get('start') or 0) * 512 == op.get('start') and c['size'] == op.get('rozmiar'):
                    return c
    raise Blad('Tego dysku już nie ma albo się zmienił. Odśwież listę dysków.')


def nasz(c):
    return next((x for x in c.get('children') or [] if x['type'] == 'crypt' and x['name'].startswith(NASZ)), None)


def folder(c):
    """Pusty folder na pliki, nazwany po partycji."""
    n = re.sub(r'[^A-Za-z0-9_-]+', '-', c.get('label') or '').strip('-_')[:24].strip('-_') or c['name']
    for i in range(1, 20):
        p = '%s/bitlocker-%s%s' % (GDZIE, n, '-%d' % i if i > 1 else '')
        if not os.path.lexists(p):
            os.mkdir(p, 0o755)
            return p
        if not os.path.islink(p) and os.path.isdir(p) and not os.path.ismount(p) and not os.listdir(p):
            return p
    raise Blad('Nie udało się utworzyć folderu dla tego dysku.')


def zamknij(nazwa, punkty_, leniwie=False):
    for m in punkty_:
        r = program('umount', *(['-l'] if leniwie else []), '--', m)
        if r.returncode:
            raise Blad('Z tego dysku ktoś teraz korzysta. Zamknij otwarte pliki i kopiowanie, a potem spróbuj ponownie.')
        if re.fullmatch(re.escape(GDZIE) + r'/bitlocker-[A-Za-z0-9_-]+', m) and not os.path.ismount(m):
            try:
                os.rmdir(m)
            except OSError:
                pass
    uruchom('cryptsetup', 'close', nazwa)


def odblokuj(o, op):
    klucz = op.get('klucz') if isinstance(op, dict) else None
    if not isinstance(klucz, str) or not 1 <= len(klucz) <= 256 or not klucz.isprintable():
        raise Blad('Wpisz klucz odzyskiwania albo hasło BitLocker.')
    sprzataj()
    c = wybrana(o, op)
    if c.get('fstype') != 'BitLocker':
        raise Blad('Ta partycja nie jest zaszyfrowana BitLockerem.')
    if nasz(c):
        raise Blad('Ta partycja jest już odblokowana.')
    nazwa = NASZ + c['name']
    r = program('cryptsetup', 'open', '--type', 'bitlk', '--readonly', '--key-file=-', c['path'], nazwa, wejscie=klucz)
    if r.returncode == 2:
        raise Blad('Ten klucz nie pasuje do tego dysku. Sprawdź, czy to klucz od tego komputera.')
    if r.returncode:
        raise Blad('Nie udało się odblokować dysku. cryptsetup: %s' % ((r.stderr or r.stdout).strip().splitlines() or ['błąd'])[-1][-200:])
    p, dm = None, '/dev/mapper/' + nazwa
    try:
        if uruchom('blockdev', '--getro', dm).strip() != '1':
            raise Blad('Nie udało się otworzyć dysku tylko do odczytu, więc został z powrotem zablokowany.')
        fs = program('blkid', '-p', '-o', 'value', '-s', 'TYPE', dm).stdout.strip()
        if fs not in ('ntfs', 'exfat', 'vfat'):
            raise Blad('Klucz jest dobry, ale panel nie zna systemu plików na tym dysku.')
        p = folder(c)
        uruchom('mount', '-t', fs, '-o', 'ro,nosuid,nodev,noexec,uid=1000,gid=1000,umask=022', dm, p)
        if not os.path.ismount(p):
            raise Blad('System nie podłączył dysku.')
    except BaseException:
        if p and os.path.ismount(p):
            program('umount', '--', p)
        if p and not os.path.ismount(p) and not os.listdir(p):
            os.rmdir(p)
        program('cryptsetup', 'close', nazwa)
        raise
    return {'ok': 'Dysk jest odblokowany. Pliki można przeglądać i kopiować, ale nie zmieniać.', 'folder': p}


def zablokuj(o, op):
    x = nasz(wybrana(o, op))
    if not x:
        raise Blad('Ta partycja nie jest odblokowana.')
    zamknij(x['name'], punkty(x))
    return {'ok': 'Dysk jest znowu zablokowany. Można go odłączyć.'}


def sprzataj():
    """Zamyka to, co zostalo po dysku wyjetym bez zablokowania, i puste foldery po restarcie."""
    for g in glob.glob(BLOKI + '/dm-*'):
        try:
            with open(g + '/dm/name', encoding='utf-8') as f:
                nazwa = f.read().strip()
            if not nazwa.startswith(NASZ) or any(os.path.exists('/dev/' + s) for s in os.listdir(g + '/slaves')):
                continue
            zamknij(nazwa, program('findmnt', '-n', '-o', 'TARGET', '-S', '/dev/mapper/' + nazwa).stdout.split(), leniwie=True)
        except (OSError, Blad) as e:
            print('sprzatanie: %s' % e, file=sys.stderr, flush=True)
    for p in glob.glob(GDZIE + '/bitlocker-*'):
        if not os.path.islink(p) and os.path.isdir(p) and not os.path.ismount(p):
            try:
                os.rmdir(p)  # usuwa tylko pusty folder
            except OSError:
                pass


def main(d):
    a = d.get('akcja')
    if a not in ('rozpoznaj', 'odblokuj', 'zablokuj'):
        raise Blad('Nieznana czynność.')
    with open(BLOKADA, 'w') as b:
        fcntl.flock(b, fcntl.LOCK_EX)
        return rozpoznaj() if a == 'rozpoznaj' else {'odblokuj': odblokuj, 'zablokuj': zablokuj}[a](d.get('dysk'), d.get('op'))


if __name__ == '__main__':
    os.umask(0o022)
    try:
        polecenie = json.loads(sys.stdin.readline(20000))
        if not isinstance(polecenie, dict):
            raise Blad('Nieznana czynność.')
        w = main(polecenie)
    except Blad as e:
        w = {'blad': str(e)}
    except Exception as e:
        print('blad: %s' % type(e).__name__, file=sys.stderr, flush=True)  # bez tresci, bo moglby w niej byc klucz
        w = {'blad': 'Nieoczekiwany błąd pomocnika: %s' % type(e).__name__}
    print(json.dumps(w), flush=True)
