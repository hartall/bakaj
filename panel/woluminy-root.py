#!/usr/bin/python3 -I
"""Pomocnik panelu mediow (root): Disk Manager. Polecenie JSON na wejsciu, odpowiedzi JSON (po jednej w wierszu) na wyjsciu.

Zasady, ktorych panel nie moze obejsc:
- dysk systemowy i kazdy dysk wpisany do /etc/fstab (biblioteka filmow) nie moze byc formatowany ani dzielony,
- dysk jest rozpoznawany po sciezce, numerze seryjnym i rozmiarze, a partycja po poczatku i rozmiarze. Gdy cos sie nie zgadza, nic nie robi,
- stale podlaczenie dopisuje do /etc/fstab jeden wiersz ze znacznikiem x-bakaj i tylko takie wiersze umie usunac. Folder zawsze lezy w /mnt.
  Gdy cokolwiek sie nie uda, wraca poprzedni fstab,
- zmniejszanie i rozszerzanie: najpierw kontrola systemu plikow i zakresu. Przy zmniejszaniu maleje system plikow, a dopiero potem partycja,
  przy rozszerzaniu odwrotnie, wiec przerwanie w polowie nie obcina danych,
- skan i test predkosci nie zmieniaja danych. Test zapisu tworzy plik tymczasowy, ktory zaraz kasuje.
Skan i test koncza sie, gdy panel zamknie wejscie.
"""
import fcntl, glob, json, mmap, os, re, select, shutil, subprocess, sys, time

SRODOWISKO = {'PATH': '/usr/sbin:/usr/bin:/sbin:/bin', 'LC_ALL': 'C.UTF-8'}
BLOKADA = '/run/panel-dyski.lock'
FSTAB = '/etc/fstab'
GDZIE = '/mnt'
NASZ = 'x-bakaj'  # opcja, ktora mount pomija, a po niej poznajemy swoje wiersze
WLASCICIEL = '1000:1000'
MB = 1 << 20
SYSTEMOWE = ('/', '/boot', '/boot/firmware', '/usr', '/var', '/home', '[SWAP]')
KOLUMNY = 'NAME,PATH,TYPE,SIZE,FSTYPE,LABEL,UUID,PARTUUID,PARTLABEL,MOUNTPOINTS,SERIAL,TRAN,RO,PTTYPE,PARTTYPE,START,PARTN,LOG-SEC'
# system plikow: (najdluzsza etykieta, typ partycji GPT, typ partycji MBR)
LINUKS, WINDOWS = '0FC63DAF-8483-4772-8E79-3D69D8477DE4', 'EBD0A0A2-B9E5-4433-87C0-68B6B72699C7'
SYSTEMY = {'ext4': (16, LINUKS, '83'), 'ntfs': (32, WINDOWS, '7'), 'exfat': (11, WINDOWS, '7'), 'vfat': (11, WINDOWS, 'c')}
TABELE = {'gpt': 'gpt', 'dos': 'dos'}
JEDNOSTKI = {'ext4': (1024, 2048, 4096), 'ntfs': (4096, 8192, 16384, 32768, 65536), 'exfat': (4096, 32768, 131072, 524288), 'vfat': (4096, 8192, 16384, 32768)}
DZIEN = 86400


class Blad(Exception):
    pass


def uruchom(*a, wejscie=None, wolno=False, timeout=900):
    try:
        r = subprocess.run(a, input=wejscie if wejscie is not None else '', capture_output=True, text=True, timeout=timeout, env=SRODOWISKO, cwd='/')
    except subprocess.TimeoutExpired:
        raise Blad('Polecenie „%s” trwało zbyt długo.' % a[0])
    except OSError:
        raise Blad('Na Raspberry Pi brakuje programu „%s”.' % a[0])
    if r.returncode and not wolno:
        raise Blad('%s: %s' % (a[0], ((r.stderr or r.stdout).strip().splitlines() or ['błąd'])[-1][-200:]))
    return r.stdout


def wypisz(d):
    print(json.dumps(d), flush=True)


# ---------- rozpoznawanie dysku ----------
def urzadzenia():
    return json.loads(uruchom('lsblk', '-J', '-b', '-o', KOLUMNY))['blockdevices']


def liczba(x):
    return x if type(x) is int and x >= 0 else -1


def dysk(o, lista=None):
    """Dysk z polecenia, o ile to wciaz ten sam."""
    o = o if isinstance(o, dict) else {}
    for d in lista if lista is not None else urzadzenia():
        if d['type'] == 'disk' and d['path'] == o.get('sciezka') and (d.get('serial') or '') == (o.get('serial') or '') and d['size'] == o.get('rozmiar'):
            if not re.fullmatch(r'/dev/(sd[a-z]{1,2}|nvme\d+n\d+|mmcblk\d+)', d['path']):
                break
            return d
    raise Blad('Tego dysku już nie ma albo został zamieniony na inny. Odśwież listę dysków.')


def czesci(d):
    return [c for c in d.get('children') or [] if c['type'] == 'part']


def punkty(x):
    return [m for m in x.get('mountpoints') or [] if m]


def z_fstab():
    with open(FSTAB, encoding='utf-8') as f:  # bez fstab nie wiadomo, co chronic, wiec blad przerywa prace
        return [l.split()[0].replace('"', '') for l in f if l.strip() and not l.lstrip().startswith('#')]


def nasze():
    """{zrodlo: folder} z wierszy dopisanych przez panel."""
    with open(FSTAB, encoding='utf-8') as f:
        l = [x.split() for x in f if x.strip() and not x.lstrip().startswith('#')]
    return {x[0]: x[1] for x in l if len(x) > 3 and NASZ in x[3].split(',')}


def zrodla(x):
    return {x['path'], 'UUID=%s' % x.get('uuid'), 'PARTUUID=%s' % x.get('partuuid'), 'LABEL=%s' % x.get('label'), 'PARTLABEL=%s' % x.get('partlabel')}


def staly(x, wpisy):
    return [w for w in wpisy if w in zrodla(x) or w.startswith('/dev/') and os.path.realpath(w) == x['path']]


def ochrona(d):
    """'system', 'biblioteka' (stale podlaczany, z fstab), 'stale' (podlaczony na stale z panelu) albo ''."""
    wszystko, stos = [], [d]
    while stos:
        x = stos.pop()
        wszystko.append(x)
        stos += x.get('children') or []
    if any(m in SYSTEMOWE for x in wszystko for m in punkty(x)):
        return 'system'
    if any(x['type'] not in ('disk', 'part') for x in wszystko):
        return 'biblioteka'  # LVM, RAID albo szyfrowanie: nie nasze
    wpisy = z_fstab()
    trafione = [w for x in wszystko for w in staly(x, wpisy)]
    return '' if not trafione else 'stale' if all(w in nasze() for w in trafione) else 'biblioteka'


def do_zmiany(o):
    d = dysk(o)
    rodzaj = ochrona(d)
    if rodzaj == 'stale':
        raise Blad('Ten dysk jest podłączony na stałe. Najpierw odłącz jego partycje.')
    if rodzaj:
        raise Blad('Ten dysk jest chroniony: jest na nim system albo biblioteka filmów. Nic nie zmieniono.')
    if d.get('ro'):
        raise Blad('Ten dysk jest zabezpieczony przed zapisem.')
    return d


def partycja(d, op):
    for c in czesci(d):
        if c['start'] * 512 == liczba(op.get('start')) and c['size'] == op.get('rozmiar'):
            return c
    raise Blad('Tej partycji już nie ma albo się zmieniła. Odśwież listę dysków.')


def odlacz(*x):
    for u in x:
        for m in punkty(u):
            try:
                uruchom('umount', '--', m, timeout=120)
            except Blad:
                raise Blad('Partycja %s jest teraz używana, więc nie można jej odłączyć. Zamknij programy, które z niej korzystają.' % u['name'])


# ---------- zmiany ----------
def etykieta(op):
    e = op.get('etykieta')
    fs = op.get('fs')
    if fs not in SYSTEMY:
        raise Blad('Nieobsługiwany system plików.')
    if not isinstance(e, str) or not re.fullmatch(r'(?:[A-Za-z0-9_][A-Za-z0-9 _-]*)?', e) or len(e) > SYSTEMY[fs][0]:
        raise Blad('Nazwa może mieć do %d znaków: litery bez polskich znaków, cyfry, spacje, - i _.' % SYSTEMY.get(fs, (11,))[0])
    return e.upper() if fs == 'vfat' else e


def typ(d, fs):
    return SYSTEMY[fs][1 if d.get('pttype') == 'gpt' else 2]


def opcje(op):
    """Jednostka alokacji (0: domyslna) i pelne formatowanie z kontrola nosnika."""
    j = op.get('jednostka') or 0
    if j and j not in JEDNOSTKI[op['fs']]:
        raise Blad('Nieobsługiwany rozmiar jednostki alokacji.')
    return j, op.get('pelne') is True


def formatuj(p, fs, e, j=0, pelne=False, sektor=512):
    uruchom('wipefs', '-a', '--', p)
    baza = {'ext4': ('mkfs.ext4', '-q', '-F', '-E', 'root_owner=' + WLASCICIEL, '-L', e), 'ntfs': ('mkfs.ntfs', *(() if pelne else ('-Q',)), '-F', '-L', e),
            'exfat': ('mkfs.exfat', '-L', e), 'vfat': ('mkfs.vfat', '-F', '32', '-n', e or 'NO NAME')}[fs]
    if j:
        baza += {'ext4': ('-b', str(j)), 'ntfs': ('-c', str(j)), 'exfat': ('-c', str(j)), 'vfat': ('-s', str(max(1, j // sektor)))}[fs]
    if pelne:
        baza += {'ext4': ('-c',), 'ntfs': (), 'exfat': ('-f',), 'vfat': ('-c',)}[fs]
    uruchom(*baza, p, timeout=2 * DZIEN if pelne else 900)
    uruchom('udevadm', 'settle', '--timeout=20', wolno=True)


def czekaj(o, start):
    """Partycja, ktora wlasnie powstala. start None: jedyna na dysku."""
    for _ in range(20):
        uruchom('udevadm', 'settle', '--timeout=20', wolno=True)
        l = [c for c in czesci(dysk(o)) if start is None or c['start'] * 512 == start]
        if len(l) == 1 and os.path.exists(l[0]['path']):
            return l[0]['path']
        time.sleep(.5)
    raise Blad('Partycja powstała, ale system jej jeszcze nie widzi. Odłącz i podłącz dysk, a potem ją sformatuj.')


def op_formatuj(o, op):
    d, e = do_zmiany(o), etykieta(op)
    o_ = opcje(op)
    c = partycja(d, op)
    odlacz(*czesci(d))
    if d.get('pttype') in TABELE:
        uruchom('sfdisk', '-q', '--part-type', d['path'], str(c['partn']), typ(d, op['fs']))
    formatuj(czekaj(o, c['start'] * 512), op['fs'], e, *o_, d['log-sec'])


def op_usun(o, op):
    d = do_zmiany(o)
    c = partycja(d, op)
    if (c.get('parttype') or '') in ('0x5', '0xf', '0x85') and any(x['partn'] > 4 for x in czesci(d)):
        raise Blad('To partycja rozszerzona. Najpierw usuń partycje, które są w środku.')
    odlacz(*czesci(d))
    uruchom('sfdisk', '-q', '--delete', d['path'], str(c['partn']))


def op_utworz(o, op):
    d, e = do_zmiany(o), etykieta(op)
    o_ = opcje(op)
    start, ile, sektor, l = liczba(op.get('start')), liczba(op.get('rozmiar')), d['log-sec'], czesci(d)
    if d.get('pttype') not in TABELE:
        raise Blad('Ten dysk nie ma tabeli partycji. Użyj „Formatuj cały dysk”.')
    if start < MB or ile < 64 * MB or start % MB or ile % MB or start + ile > d['size'] - MB:
        raise Blad('Nieprawidłowy rozmiar partycji.')
    if any(start < c['start'] * 512 + c['size'] and c['start'] * 512 < start + ile for c in l):
        raise Blad('To miejsce jest już zajęte. Odśwież listę dysków.')
    if d['pttype'] == 'dos':
        if len(l) >= 4 or any((c.get('parttype') or '') in ('0x5', '0xf', '0x85') for c in l):
            raise Blad('Tabela MBR nie pomieści kolejnej partycji.')
        if (start + ile) // sektor > 2 ** 32 - 1:
            raise Blad('Tabela MBR obsługuje tylko 2 TB. Użyj GPT.')
    odlacz(*l)
    uruchom('sfdisk', '-q', '--append', '--wipe-partitions', 'always', d['path'],
            wejscie='start=%d, size=%d, type=%s\n' % (start // sektor, ile // sektor, typ(d, op['fs'])))
    formatuj(czekaj(o, start), op['fs'], e, *o_, sektor)


def op_dysk(o, op):
    d, e, tabela = do_zmiany(o), etykieta(op), op.get('tabela')
    o_ = opcje(op)
    if tabela not in TABELE:
        raise Blad('Nieobsługiwana tabela partycji.')
    if tabela == 'dos' and d['size'] // d['log-sec'] > 2 ** 32 - 1:
        raise Blad('Tabela MBR obsługuje tylko 2 TB. Użyj GPT.')
    odlacz(d, *czesci(d))
    for c in czesci(d):
        uruchom('wipefs', '-a', '--', c['path'])
    uruchom('wipefs', '-a', '--', d['path'])
    uruchom('sfdisk', '-q', '--wipe', 'always', '--wipe-partitions', 'always', d['path'],
            wejscie='label: %s\nstart=%d, type=%s\n' % (tabela, MB // d['log-sec'], SYSTEMY[op['fs']][1 if tabela == 'gpt' else 2]))
    formatuj(czekaj(o, None), op['fs'], e, *o_, d['log-sec'])


def op_tabela(o, op):
    """Pusta tabela partycji: inicjowanie nowego dysku albo zamiana GPT i MBR, gdy nie ma na nim partycji."""
    d, tabela = do_zmiany(o), op.get('tabela')
    if tabela not in TABELE:
        raise Blad('Nieobsługiwana tabela partycji.')
    if czesci(d):
        raise Blad('Na tym dysku są partycje. Najpierw je usuń.')
    if tabela == 'dos' and d['size'] // d['log-sec'] > 2 ** 32 - 1:
        raise Blad('Tabela MBR obsługuje tylko 2 TB. Użyj GPT.')
    odlacz(d)
    uruchom('wipefs', '-a', '--', d['path'])
    uruchom('sfdisk', '-q', '--wipe', 'always', d['path'], wejscie='label: %s\n' % tabela)
    uruchom('udevadm', 'settle', '--timeout=20', wolno=True)


# ---------- zmniejszanie i rozszerzanie ----------
def kod(*a, wejscie='', timeout=DZIEN):
    """(kod wyjscia, wszystko, co program napisal)."""
    try:
        r = subprocess.run(a, input=wejscie, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', timeout=timeout, env=SRODOWISKO, cwd='/')
    except subprocess.TimeoutExpired:
        raise Blad('Polecenie „%s” trwało zbyt długo.' % a[0])
    except OSError:
        raise Blad('Na Raspberry Pi brakuje programu „%s”.' % a[0])
    return r.returncode, r.stdout


def zakres(d, c):
    """(najmniejszy, najwiekszy) rozmiar partycji w bajtach. Partycja musi byc odlaczona."""
    fs = c.get('fstype')
    if fs not in ('ext4', 'ntfs'):
        raise Blad('Rozmiar można zmieniać tylko partycjom ext4 i NTFS. Dla innych nie ma na Raspberry Pi bezpiecznego narzędzia.')
    if d.get('pttype') not in TABELE:
        raise Blad('Ten dysk nie ma tabeli partycji. Użyj „Formatuj cały dysk”.')
    if any((x.get('parttype') or '') in ('0x5', '0xf', '0x85') for x in czesci(d)):
        raise Blad('Na dysku jest partycja rozszerzona. Takiego układu panel nie zmienia.')
    start, rozmiar = c['start'] * 512, c['size']
    koniec = min([x['start'] * 512 for x in czesci(d) if x['start'] > c['start']] + [d['size'] - MB])
    if d['pttype'] == 'dos':
        koniec = min(koniec, (2 ** 32 - 1) * d['log-sec'])
    najwiekszy = rozmiar + max(0, koniec - start - rozmiar) // MB * MB
    if fs == 'ext4':
        n, t = kod('resize2fs', '-P', c['path'], timeout=300)
        m, b = re.search(r'minimum size[^:]*: (\d+)', t), re.search(r'Block size:\s+(\d+)', uruchom('tune2fs', '-l', c['path']))
        if n or not m or not b:
            raise Blad('Nie udało się obliczyć możliwego rozmiaru. Najpierw sprawdź system plików tej partycji.')
        najmniejszy = int(m[1]) * int(b[1])
    else:
        n, t = kod('ntfsresize', '--info', '--no-progress-bar', c['path'], timeout=1800)
        m = re.search(r'resize at (\d+) bytes', t)
        if n or not m:
            raise Blad('Ta partycja NTFS nie została poprawnie zamknięta w Windows albo ma błędy. Podłącz ją do komputera z Windows, sprawdź dysk (chkdsk) i wyłącz system poleceniem „Zamknij”.')
        najmniejszy = int(m[1])
    najmniejszy = -(-(najmniejszy + max(64 * MB, najmniejszy // 50)) // MB) * MB  # zapas, bo to szacunek
    return min(najmniejszy, rozmiar), najwiekszy


def policz_zakres(o, op):
    d = do_zmiany(o)
    c = partycja(d, op)
    odlacz(c)
    a, b = zakres(d, c)
    return {'ok': 'Gotowe.', 'min': a, 'max': b}


def zmien_koniec(o, d, c, nowy):
    """Zmienia tylko rozmiar partycji i czeka, az system go zobaczy."""
    uruchom('sfdisk', '-q', '-N', str(c['partn']), d['path'], wejscie='size=%d\n' % (nowy // d['log-sec']))
    for _ in range(20):
        uruchom('udevadm', 'settle', '--timeout=20', wolno=True)
        for x in czesci(dysk(o)):
            if x['start'] == c['start'] and x['size'] == nowy:
                return
        time.sleep(.5)
    raise Blad('System nie potwierdził nowego rozmiaru partycji. Odłącz i podłącz dysk, a potem odśwież listę.')


def op_rozmiar(o, op):
    d, nowy = do_zmiany(o), liczba(op.get('nowy'))
    c = partycja(d, op)
    odlacz(*czesci(d))
    a, b = zakres(d, c)
    if nowy % MB and nowy != b or not a <= nowy <= b or abs(nowy - c['size']) < MB:
        raise Blad('Nieprawidłowy rozmiar partycji.')
    p, mniejszy = c['path'], nowy < c['size']
    if c['fstype'] == 'ext4':
        if kod('e2fsck', '-f', '-p', p)[0] > 1:
            raise Blad('Ta partycja ma błędy. Najpierw użyj „Sprawdź system plików” i napraw je. Nic nie zmieniono.')
        if mniejszy:
            uruchom('resize2fs', p, '%dK' % ((nowy - MB) // 1024), timeout=DZIEN)
        zmien_koniec(o, d, c, nowy)
        uruchom('resize2fs', p, timeout=DZIEN)
        return
    zgoda = {'wejscie': 'y\n', 'timeout': DZIEN}  # ntfsresize pyta o potwierdzenie; bez --force odmawia, gdy partycja ma bledy
    if mniejszy:
        uruchom('ntfsresize', '--no-action', '--no-progress-bar', '--size', str(nowy - MB), p, **zgoda)
        uruchom('ntfsresize', '--no-progress-bar', '--size', str(nowy - MB), p, **zgoda)
        zmien_koniec(o, d, c, nowy)
    else:
        zmien_koniec(o, d, c, nowy)
        uruchom('ntfsresize', '--no-progress-bar', p, **zgoda)


# ---------- sprawdzanie systemu plikow ----------
def sprawdz(o, op):
    """Samo skanowanie niczego nie zapisuje; naprawa jest osobno i nie dziala na dyskach chronionych."""
    naprawa = op.get('napraw') is True
    d = do_zmiany(o) if naprawa else dysk(o)
    rodzaj, c = ochrona(d), partycja(d, op)
    fs = c.get('fstype')
    if rodzaj == 'system':
        raise Blad('To partycja działającego systemu. Raspberry Pi sprawdza ją samo przy uruchamianiu.')
    if rodzaj and punkty(c):
        raise Blad('Ta partycja jest teraz podłączona na stałe, a sprawdzać można tylko odłączoną. Nic nie zmieniono.')
    if fs not in SYSTEMY:
        raise Blad('Tego systemu plików nie można tu sprawdzić.')
    odlacz(c)
    n, t = kod(*{'ext4': ('e2fsck', '-f', '-y' if naprawa else '-n'), 'ntfs': ('ntfsfix',) if naprawa else ('ntfsfix', '-n'), 'exfat': ('fsck.exfat', '-y' if naprawa else '-n'),
                 'vfat': ('fsck.vfat', '-a' if naprawa else '-n')}[fs], c['path'])
    if fs == 'ext4':
        w = 'blad' if n >= 8 else 'bledy' if n & 4 else 'naprawione' if n else 'czysty'
    elif fs == 'exfat':
        w = {0: 'czysty', 1: 'naprawione', 4: 'bledy'}.get(n, 'blad')
    elif fs == 'vfat':
        w = {0: 'czysty', 1: 'naprawione' if naprawa else 'bledy'}.get(n, 'blad')
    else:
        w = 'bledy' if n else 'naprawione' if naprawa else 'czysty'
    return {'ok': 'Gotowe.', 'wynik': w, 'szczegoly': [l.rstrip()[-200:] for l in re.split(r'[\r\n]+', t) if l.strip()][-12:]}


# ---------- skanowanie i odlaczanie dyskow ----------
def skanuj():
    for p in glob.glob('/sys/class/scsi_host/host*/scan'):
        try:
            with open(p, 'w') as f:
                f.write('- - -')
        except OSError:
            pass
    uruchom('udevadm', 'settle', '--timeout=10', wolno=True)
    return {'ok': 'Dyski przeskanowane.'}


def wyjmij(o):
    """Zapisuje dane, odlacza partycje i wylacza dysk w systemie. Wraca po ponownym skanowaniu albo podlaczeniu kabla."""
    d = do_zmiany(o)
    if not re.fullmatch(r'/dev/sd[a-z]{1,2}', d['path']):
        raise Blad('Tego dysku nie można wyłączyć z panelu.')
    odlacz(d, *czesci(d))
    os.sync()
    uruchom('blockdev', '--flushbufs', d['path'])
    with open('/sys/block/%s/device/delete' % d['name'], 'w') as f:
        f.write('1')
    return {'ok': 'Dysk jest wyłączony. Możesz go odpiąć.'}


def op_etykieta(o, op):
    d = dysk(o)
    rodzaj = ochrona(d)
    if rodzaj == 'system':
        raise Blad('Nazw partycji na dysku systemowym nie można zmieniać.')
    c = partycja(d, op)
    e = etykieta(dict(op, fs=c.get('fstype')))
    if rodzaj:
        if c.get('fstype') != 'ext4' or 'LABEL=%s' % c.get('label') in z_fstab():
            raise Blad('Nazwy tej partycji nie można zmienić, bo dysk jest stale podłączony.')
    elif c['fstype'] != 'ext4':
        odlacz(c)
    uruchom(*{'ext4': ('e2label', c['path'], e), 'ntfs': ('ntfslabel', c['path'], e), 'exfat': ('exfatlabel', c['path'], e),
              'vfat': ('fatlabel', c['path'], e or 'NO NAME')}[c['fstype']])
    uruchom('udevadm', 'trigger', '--settle', '--name-match=' + c['path'], wolno=True)


# ---------- stale podlaczenie ----------
def zapisz_fstab(tekst):
    t = FSTAB + '.panel'
    with open(t, 'w', encoding='utf-8', newline='') as f:
        f.write(tekst)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(t, 0o644)
    os.replace(t, FSTAB)
    uruchom('systemctl', 'daemon-reload', wolno=True)


def bledy_fstab():
    """Liczba bledow w fstab. findmnt pisze podsumowanie na stderr, a gdy wszystko jest dobrze, tylko „Success” na stdout."""
    t = kod('findmnt', '--verify', '--tab-file', FSTAB, timeout=60)[1]
    if re.search(r'^Success, no errors', t, re.M):
        return 0
    m = re.search(r'(\d+) parse errors?, (\d+) errors?', t)
    if not m:
        raise Blad('Nie udało się sprawdzić pliku fstab. Nic nie zmieniono.')
    return int(m[1]) + int(m[2])


def fstab():
    with open(FSTAB, encoding='utf-8', newline='') as f:
        return f.read()


def op_podlacz(o, op):
    lista = urzadzenia()
    d = dysk(o, lista)
    if ochrona(d) == 'system':
        raise Blad('Partycji na dysku systemowym nie można tak podłączać.')
    c, nazwa = partycja(d, op), op.get('nazwa')
    fs, uuid = c.get('fstype'), c.get('uuid') or ''
    if not isinstance(nazwa, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,30}', nazwa):
        raise Blad('Nazwa folderu może mieć do 31 znaków: litery bez polskich znaków, cyfry, - i _.')
    if fs not in SYSTEMY or not re.fullmatch(r'[A-Za-z0-9-]{4,64}', uuid):
        raise Blad('Tej partycji nie można podłączyć na stałe. Najpierw ją sformatuj.')
    if staly(c, z_fstab()):
        raise Blad('Ta partycja jest już podłączona na stałe.')
    if sum(x.get('uuid') == uuid for y in lista for x in [y, *(y.get('children') or [])]) != 1:
        raise Blad('Dwa dyski mają ten sam identyfikator, na przykład po klonowaniu. Odłącz jeden z nich.')
    folder, stary = os.path.join(GDZIE, nazwa), fstab()
    if any(l.split()[1:2] == [folder] for l in stary.splitlines() if not l.lstrip().startswith('#')):
        raise Blad('Folder „%s” jest już zajęty przez inny dysk.' % folder)
    nowy = not os.path.lexists(folder)
    if not nowy and (os.path.islink(folder) or not os.path.isdir(folder) or os.path.ismount(folder) or os.listdir(folder)):
        raise Blad('Folder „%s” już istnieje i nie jest pusty. Wybierz inną nazwę.' % folder)
    odlacz(c)
    if not os.path.lexists(FSTAB + '.przed-panelem'):
        shutil.copy2(FSTAB, FSTAB + '.przed-panelem')
    opcje = ('defaults,noatime' if fs == 'ext4' else 'defaults,uid=1000,gid=1000,umask=022') + ',nosuid,nodev,nofail,x-systemd.device-timeout=10s,' + NASZ
    if nowy:
        os.mkdir(folder, 0o755)
    try:
        przed = bledy_fstab()
        zapisz_fstab(stary + ('' if stary.endswith('\n') else '\n') + 'UUID=%s %s %s %s 0 %d\n' % (uuid, folder, fs, opcje, 2 if fs == 'ext4' else 0))
        if bledy_fstab() > przed:
            raise Blad('System nie przyjął nowego wpisu.')
        uruchom('mount', folder, timeout=120)
        if not os.path.ismount(folder):
            raise Blad('System nie podłączył dysku.')
    except BaseException as e:
        if fstab() != stary:
            zapisz_fstab(stary)
        if os.path.ismount(folder):
            uruchom('umount', '--', folder, wolno=True)
        if nowy and not os.path.ismount(folder):
            os.rmdir(folder)
        if isinstance(e, Blad):
            raise Blad('Nie udało się podłączyć dysku, przywrócono poprzednie ustawienia. %s' % e)
        raise
    if fs == 'ext4' and os.stat(folder).st_uid == 0 and set(os.listdir(folder)) <= {'lost+found'}:
        os.chown(folder, *map(int, WLASCICIEL.split(':')))  # pusty dysk sformatowany gdzie indziej: bez tego nie daloby sie na nim zapisywac


def op_odlacz(o, op):
    c = partycja(dysk(o), op)
    moje = [(w, f) for w, f in nasze().items() if w in zrodla(c)]
    if len(moje) != 1 or not re.fullmatch(re.escape(GDZIE) + r'/[A-Za-z0-9_-]+', moje[0][1]):
        raise Blad('Ta partycja nie została podłączona z panelu, więc nie można jej tu odłączyć.')
    zrodlo, folder = moje[0]
    odlacz(c)
    zapisz_fstab(''.join(l for l in fstab().splitlines(True) if l.lstrip().startswith('#') or l.split()[:2] != [zrodlo, folder] or NASZ not in l.split()[3].split(',')))
    if os.path.isdir(folder) and not os.path.ismount(folder) and not os.listdir(folder):
        os.rmdir(folder)


def op_folder(o, op):
    """Zmiana folderu podlaczenia. Gdy nowy sie nie uda, wraca poprzedni."""
    c = partycja(dysk(o), op)
    stary = [f for w, f in nasze().items() if w in zrodla(c)]
    if len(stary) != 1:
        raise Blad('Ta partycja nie została podłączona z panelu, więc nie można jej tu odłączyć.')
    if op.get('nazwa') == os.path.basename(stary[0]):
        raise Blad('Partycja jest już w tym folderze.')
    op_odlacz(o, op)
    try:
        op_podlacz(o, op)
    except Blad:
        op_podlacz(o, dict(op, nazwa=os.path.basename(stary[0])))
        raise


OPERACJE = {'folder': op_folder, 'tabela': op_tabela, 'rozmiar': op_rozmiar, 'podlacz': op_podlacz, 'odlacz': op_odlacz, 'formatuj': op_formatuj, 'usun': op_usun, 'utworz': op_utworz, 'dysk': op_dysk, 'etykieta': op_etykieta}


# ---------- S.M.A.R.T. ----------
def smartctl(d, *a):
    """Obudowy USB roznie przekazuja S.M.A.R.T., wiec probuje po kolei."""
    if not shutil.which('smartctl', path=SRODOWISKO['PATH']):
        raise Blad('Brakuje programu smartmontools. Uruchom jeszcze raz polecenie włączające Disk Managera.')
    for sposob in ((), ('-d', 'sat'), ('-d', 'sntjmicron'), ('-d', 'sntrealtek')) if d.get('tran') == 'usb' else ((),):
        try:
            w = json.loads(uruchom('smartctl', '-j', *a, *sposob, d['path'], wolno=True, timeout=60))
        except ValueError:
            continue
        if any(k in w for k in ('ata_smart_attributes', 'nvme_smart_health_information_log')) or '-t' in a and not w.get('smartctl', {}).get('exit_status', 1) & 7:
            return w
    return None


def smart(o):
    d = dysk(o)
    w = None if d['path'].startswith('/dev/mmcblk') else smartctl(d, '-a')
    klucze = ('smart_status', 'temperature', 'power_on_time', 'power_cycle_count', 'ata_smart_attributes', 'ata_smart_data', 'ata_smart_self_test_log',
              'nvme_smart_health_information_log', 'nvme_self_test_log', 'logical_block_size', 'rotation_rate')
    return {'smart': {k: w[k] for k in klucze if k in w} if w else None}


def smart_test(o):
    d = dysk(o)
    if d['path'].startswith('/dev/mmcblk') or not smartctl(d, '-t', 'short'):
        raise Blad('Ten dysk nie obsługuje testu S.M.A.R.T.')
    return {'ok': 'Test dysku ruszył.'}


# ---------- skan i predkosc ----------
def przerwane():
    return bool(select.select([sys.stdin], [], [], 0)[0]) and not os.read(0, 100)


def czytaj_blok(f, bufor, gdzie, ile):
    return os.preadv(f, [memoryview(bufor)[:ile]], gdzie)


def skan(o):
    """Czyta caly dysk i liczy miejsca, ktorych nie da sie odczytac. Niczego nie zapisuje."""
    d, blok = dysk(o), 4 * MB
    uruchom('ionice', '-c', '3', '-p', str(os.getpid()), wolno=True)
    f, bufor, zle, ostatnio, od = os.open(d['path'], os.O_RDONLY | os.O_DIRECT), mmap.mmap(-1, blok), 0, 0, time.monotonic()
    try:
        gdzie = 0
        while gdzie < d['size']:
            if przerwane():
                return {'ok': 'Skan przerwany.', 'przerwane': True}
            ile = min(blok, d['size'] - gdzie)
            try:
                if not czytaj_blok(f, bufor, gdzie, ile):
                    raise Blad('Dysk przestał odpowiadać w trakcie skanu.')
            except OSError:
                if not os.path.exists(d['path']):
                    raise Blad('Dysk został odłączony w trakcie skanu.')
                for m in range(gdzie, gdzie + ile, 4096):  # dokladnie, ktore kawalki sa zle
                    if przerwane():
                        return {'ok': 'Skan przerwany.', 'przerwane': True}
                    try:
                        czytaj_blok(f, bufor, m, 4096)
                    except OSError:
                        zle += 1
                    if zle >= 1000:
                        return {'ok': 'Skan przerwany: ponad 1000 uszkodzonych miejsc. Skopiuj dane z tego dysku.', 'zle': zle}
            gdzie += ile
            t = time.monotonic()
            if t - ostatnio > 1:
                ostatnio = t
                wypisz({'postep': gdzie / d['size'], 'zle': zle, 'zostalo': int((t - od) * (d['size'] - gdzie) / gdzie)})
    finally:
        os.close(f)
    return {'ok': 'Skan zakończony: uszkodzone miejsca: %d.' % zle if zle else 'Skan zakończony. Nie ma uszkodzonych miejsc.', 'zle': zle}


def mierz(f, czynnosc, ile, od, czesc):
    t, zrobione, blok = time.monotonic(), 0, 4 * MB
    while zrobione < ile:
        if przerwane():
            return None
        if czynnosc(f, zrobione, blok) != blok:
            break
        zrobione += blok
        if zrobione % (32 * MB) == 0:
            wypisz({'postep': od + czesc * zrobione / ile})
    if czynnosc is not None and od:
        os.fsync(f)
    return zrobione / 1e6 / max(.001, time.monotonic() - t)


def predkosc(o):
    d, bufor = dysk(o), mmap.mmap(-1, 4 * MB)
    bufor.write(os.urandom(4 * MB))
    ile = min(512 * MB, d['size'] // (8 * MB) * (4 * MB))
    f = os.open(d['path'], os.O_RDONLY | os.O_DIRECT)
    try:
        odczyt = mierz(f, lambda f, g, b: os.preadv(f, [bufor], g), ile, 0, .5)
    finally:
        os.close(f)
    if odczyt is None:
        return {'ok': 'Test przerwany.', 'przerwane': True}
    zapis = None
    for c in [d, *czesci(d)]:
        m = next((m for m in punkty(c) if m.startswith('/') and m not in ('/boot', '/boot/firmware')), None)
        if m and not os.statvfs(m).f_flag & os.ST_RDONLY and shutil.disk_usage(m).free > 2 * 10 ** 9:
            p = os.path.join(m, '.bakaj-test-predkosci-%d' % os.getpid())
            f = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_DIRECT, 0o600)
            try:
                zapis = mierz(f, lambda f, g, b: os.pwritev(f, [bufor], g), 256 * MB, .5, .5)
            finally:
                os.close(f)
                os.unlink(p)
            break
    return {'ok': 'Test prędkości zakończony.', 'odczyt': round(odczyt), 'zapis': round(zapis) if zapis else None}


def main(d):
    a = d.get('akcja')
    if a == 'smart':
        return smart(d.get('dysk'))
    with open(BLOKADA, 'w') as b:
        try:
            fcntl.flock(b, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Blad('Inna operacja na dyskach jeszcze trwa.')
        if a == 'zmien':
            op = d.get('op')
            if not isinstance(op, dict) or op.get('typ') not in OPERACJE:
                raise Blad('Nieznana czynność.')
            OPERACJE[op['typ']](d.get('dysk'), op)
            return {'ok': 'Gotowe.'}
        if a == 'skanuj':
            return skanuj()
        if a == 'wyjmij':
            return wyjmij(d.get('dysk'))
        if a in ('zakres', 'sprawdz'):
            op = d.get('op') if isinstance(d.get('op'), dict) else {}
            return (policz_zakres if a == 'zakres' else sprawdz)(d.get('dysk'), op)
        if a in ('skan', 'predkosc', 'smart-test'):
            return {'skan': skan, 'predkosc': predkosc, 'smart-test': smart_test}[a](d.get('dysk'))
    raise Blad('Nieznana czynność.')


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
        print('blad: %r' % e, file=sys.stderr, flush=True)
        w = {'blad': 'Nieoczekiwany błąd pomocnika: %s' % type(e).__name__}
    wypisz(w)
