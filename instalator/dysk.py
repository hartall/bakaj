"""Dysk na filmy: wybor, sprawdzenie, formatowanie i stale podlaczenie w /mnt/media.

Zmiany robi pomocnik Disk Managera (panel/partycje-root.py). Pilnuje on, zeby nie ruszyc dysku systemowego ani zadnego z /etc/fstab,
i rozpoznaje dysk po numerze seryjnym i rozmiarze, wiec zamiana dyskow w trakcie instalacji przerywa prace.
"""
import importlib.machinery, importlib.util, json, os, time
from okna import Blad, Koniec, info, pasek, pisz, pytanie, sh, wpisz, wybor

CEL = '/mnt/media'
PODGLAD = '/run/bakaj-podglad'
ZNAK = '.bakaj-dysk'  # po tym pliku instalator poznaje dysk ze starszej instalacji BAKAJ
SLOWO = 'FORMATUJ'
MINIMUM = 30 * 10 ** 9
pomocnik = None  # modul panel/partycje-root.py
PLIK = ''


def wczytaj(panel):
    global pomocnik, PLIK
    PLIK = os.path.join(panel, 'partycje-root.py')
    l = importlib.machinery.SourceFileLoader('partycje_root', PLIK)
    pomocnik = importlib.util.module_from_spec(importlib.util.spec_from_loader('partycje_root', l))
    l.exec_module(pomocnik)


def polecenie(**d):
    """Jedno polecenie dla pomocnika, ktory dziala tu jako root."""
    w = json.loads(sh('python3', '-I', PLIK, root=True, wejscie=json.dumps(d) + '\n').strip().splitlines()[-1])
    if w.get('blad'):
        raise Blad(w['blad'])
    return w


def gb(b):
    return '%.1f TB' % (b / 1e12) if b >= 1e12 else '%d GB' % round(b / 1e9)


def opis(d):
    return '%s, %s (%s)' % ((d.get('model') or d.get('label') or 'Dysk').strip(), gb(d['size']), d['path'])


def ident(d):
    return {'sciezka': d['path'], 'serial': d.get('serial') or '', 'rozmiar': d['size']}


def lista():
    """Wszystkie dyski z modelem; kolumny jak w pomocniku."""
    return json.loads(sh('lsblk', '-J', '-b', '-o', pomocnik.KOLUMNY + ',MODEL', tajne=True))['blockdevices']


def kandydaci(dyski, zrodlo=''):
    """Dyski, ktore wolno sformatowac. zrodlo: folder instalatora, wiec pendrive, z ktorego dziala, tez odpada."""
    w = []
    for d in dyski:
        if d['type'] != 'disk' or d['size'] < 10 ** 9 or not d['path'].startswith(('/dev/sd', '/dev/nvme')) or pomocnik.ochrona(d):
            continue
        punkty = [m for x in [d, *pomocnik.czesci(d)] for m in pomocnik.punkty(x)]
        if any(zrodlo == m or zrodlo.startswith(m.rstrip('/') + '/') for m in punkty):
            continue
        w.append(d)
    return w


def systemy(d):
    """Partycje z danymi albo caly dysk z systemem plikow bez partycji."""
    return pomocnik.czesci(d) or ([d] if d.get('fstype') else [])


def zajrzyj(p):
    """(nazwy plikow i folderow, zajete bajty, dysk BAKAJ); None, gdy zawartosci nie da sie odczytac. Montuje tylko do odczytu."""
    if not p.get('fstype') or p['fstype'] == 'swap':
        return None
    m, moj = next(iter(pomocnik.punkty(p)), None), False
    if not m or not m.startswith('/'):
        sh('mkdir', '-p', PODGLAD, root=True)
        opcje = 'ro,nosuid,nodev,noexec' + (',noload' if p['fstype'] in ('ext3', 'ext4') else '')
        try:
            sh('mount', '-o', opcje, p['path'], PODGLAD, root=True, timeout=60)
        except Blad:
            return None
        m, moj = PODGLAD, True
    try:
        nazwy = sh('ls', '-A', m, root=True, timeout=60).splitlines()
        zajete = int(sh('df', '-B1', '--output=used', m, root=True, timeout=60).split()[-1])
        return [n for n in nazwy if n not in ('lost+found', ZNAK, 'System Volume Information', '$RECYCLE.BIN')], zajete, ZNAK in nazwy
    except (Blad, ValueError):
        return None
    finally:
        if moj:
            sh('umount', PODGLAD, root=True, wolno=True)


def czytelny(d):
    """Czyta trzy miejsca dysku i pyta o S.M.A.R.T. Zwraca ostrzezenie albo ''."""
    if d.get('ro'):
        raise Blad('Ten dysk jest zabezpieczony przed zapisem.')
    for czesc in (0, .5, .98):
        blok = int(d['size'] * czesc) // (4 << 20)
        try:
            sh('dd', 'if=' + d['path'], 'of=/dev/null', 'bs=4M', 'count=16', 'iflag=direct', 'skip=%d' % blok, root=True, timeout=90)
        except Blad:
            raise Blad('Nie można odczytać tego dysku. Jest uszkodzony, źle podłączony albo ma za mało prądu.')
    try:
        s = polecenie(akcja='smart', dysk=ident(d)).get('smart') or {}
    except Blad:
        return ''  # bez smartmontools albo obudowa USB nie przekazuje S.M.A.R.T.
    return 'Dysk zgłasza, że może się wkrótce zepsuć (S.M.A.R.T.). Lepiej użyć innego.' if (s.get('smart_status') or {}).get('passed') is False else ''


def podlaczony():
    return os.path.ismount(CEL)


def wybierz(zrodlo):
    """Pyta o dysk. Zwraca {'co': 'jest'|'zostaw'|'formatuj', 'dysk': ..., 'opis': ...}; bez dysku instalacja nie idzie dalej."""
    if podlaczony():
        if not os.access(CEL, os.W_OK):
            raise Blad('W %s jest już podłączony dysk, ale nie można na nim zapisywać.' % CEL)
        info('Dysk na filmy jest już podłączony w %s. Instalator użyje go bez formatowania.' % CEL)
        return {'co': 'jest', 'opis': 'już podłączony, bez formatowania'}
    while True:
        l = kandydaci(lista(), zrodlo)
        if not l:
            if not pytanie('Podłącz dysk USB na filmy.\n\nBAKAJ potrzebuje zewnętrznego dysku i bez niego instalacja się nie zakończy. '
                           'Podłącz go do niebieskiego portu USB 3 i poczekaj kilka sekund.\n\nNie widać dysku? Duży dysk może wymagać własnego zasilacza.',
                           'Sprawdź ponownie', 'Przerwij'):
                raise Koniec
            continue
        d = l[0] if len(l) == 1 else None
        if d is None:
            sciezka = wybor('Na którym dysku mają być filmy?', [(x['path'], opis(x)) for x in l] + [('', 'Odśwież listę')])
            if sciezka is None:
                raise Koniec
            d = next((x for x in l if x['path'] == sciezka), None)
            if d is None:
                continue
        w = _sprawdz(d)
        if w:
            return w


def _sprawdz(d):
    """Co zrobic z wybranym dyskiem; None: wroc do wyboru."""
    n = opis(d)
    pisz('   Sprawdzam dysk: ' + n)
    try:
        uwaga = czytelny(d)
    except Blad as e:
        info('%s\n\n%s\n\nPodłącz inny dysk albo sprawdź kabel.' % (n, e), 'Wróć')
        return None
    if d['size'] < MINIMUM:
        uwaga = (uwaga + '\n' if uwaga else '') + 'Dysk jest mały. Zmieści się na nim najwyżej kilka filmów.'
    if uwaga and not pytanie('%s\n\n%s\n\nUżyć go mimo to?' % (n, uwaga), 'Użyj', 'Wróć', False):
        return None
    podglad = [(p, zajrzyj(p)) for p in systemy(d)]
    nasz = [p for p, z in podglad if z and z[2] and p['type'] == 'part' and p['fstype'] == 'ext4' and p.get('uuid')]
    if len(nasz) == 1:
        co = wybor('%s\n\nTen dysk był już używany przez BAKAJ. Co z nim zrobić?' % n,
                   [('zostaw', 'Zostaw filmy i użyj dysku (zalecane)'), ('formatuj', 'Skasuj wszystko i zacznij od nowa')], 'Wróć')
        if co == 'zostaw':
            return {'co': 'zostaw', 'dysk': d, 'start': nasz[0]['start'], 'opis': n + ', filmy zostają'}
        if co is None:
            return None
    if not podglad:
        tresc = 'Dysk wygląda na pusty: nie ma na nim żadnej partycji.'
    else:
        tresc = 'Na dysku są już dane:\n' + '\n'.join('  ' + _opis_partycji(p, z) for p, z in podglad[:6])
    pelny = any(z is None or z[0] for _, z in podglad)
    pytam = '%s\n\n%s\n\nBAKAJ musi sformatować CAŁY dysk. Wszystko, co na nim jest, zostanie bezpowrotnie skasowane.' % (n, tresc)
    if pelny:
        while True:
            t = wpisz(pytam + '\n\nJeśli to właściwy dysk i nie potrzebujesz tych danych, wpisz: ' + SLOWO)
            if t is None:
                return None
            if t.strip().upper() == SLOWO:
                break
    elif not pytanie(pytam, 'Formatuj', 'Wróć', False):
        return None
    return {'co': 'formatuj', 'dysk': d, 'opis': n + ', zostanie sformatowany'}


def _opis_partycji(p, z):
    nazwa = '%s (%s, %s)' % (p.get('label') or p['name'], p.get('fstype') or 'nieznany system plików', gb(p['size']))
    if z is None:
        return nazwa + ': nie można odczytać zawartości'
    if not z[0]:
        return nazwa + ': pusta'
    return '%s: zajęte %s, m.in. %s' % (nazwa, gb(z[1]) if z[1] >= 1e9 else '%d MB' % (z[1] // 10 ** 6), ', '.join(z[0][:5]))


def przygotuj(w):
    """Formatuje (gdy tak wybrano) i podlacza dysk na stale."""
    if w['co'] == 'jest' or podlaczony():
        _znak()
        return
    if w['co'] == 'formatuj' and not w.get('gotowe'):
        pisz('   Formatuję: ' + w['opis'])
        pasek.praca('Formatuję dysk', 0, .6)
        for proba in range(3):
            try:
                polecenie(akcja='zmien', dysk=ident(w['dysk']), op={'typ': 'dysk', 'tabela': 'gpt', 'fs': 'ext4', 'etykieta': 'BAKAJ'})
                break
            except Blad as e:
                if proba == 2 or 'używana' not in str(e):
                    raise
                time.sleep(4)  # pulpit wlasnie otwiera dysk
        w['gotowe'] = True  # po ponowieniu kroku nie formatuj drugi raz
    pasek.praca('Podłączam dysk na stałe', .6, .8)
    for proba in range(5):  # pulpit moze w miedzyczasie sam podlaczyc nowa partycje
        d = next((x for x in lista() if ident(x) == ident(w['dysk'])), None)
        czesci = [p for p in (pomocnik.czesci(d) if d else []) if w['co'] == 'formatuj' or p['start'] == w['start']]
        try:
            if len(czesci) != 1:
                raise Blad('Nie widać partycji na dysku. Odłącz dysk, podłącz go ponownie i spróbuj jeszcze raz.')
            polecenie(akcja='zmien', dysk=ident(d), op={'typ': 'podlacz', 'nazwa': os.path.basename(CEL), 'start': czesci[0]['start'] * 512, 'rozmiar': czesci[0]['size']})
            break
        except Blad:
            if proba == 4:
                raise
            time.sleep(3)
    # bez znacznika panelu dysk z filmami jest chroniony: Disk Manager go nie odlaczy ani nie sformatuje
    sh('sed', '-i', r'\# %s #s/,%s\b//' % (CEL, pomocnik.NASZ), pomocnik.FSTAB, root=True)
    sh('systemctl', 'daemon-reload', root=True)
    _znak()
    pasek.praca('Sprawdzam zapis i odczyt', .8, 1)
    proba_zapisu()


def _znak():
    p = os.path.join(CEL, ZNAK)
    if not os.path.exists(p):
        with open(p, 'w', encoding='utf-8') as f:
            f.write('Dysk z filmami BAKAJ. Nie usuwaj tego pliku.\n')


def proba_zapisu(ile=64):
    """Zapisuje i odczytuje losowe dane, zeby wykryc uszkodzony albo podrobiony dysk."""
    p, wzor = os.path.join(CEL, '.bakaj-proba'), os.urandom(1 << 20)
    try:
        with open(p, 'wb') as f:
            for i in range(ile):
                f.write(i.to_bytes(4, 'big') + wzor[4:])
            f.flush()
            os.fsync(f.fileno())
            os.posix_fadvise(f.fileno(), 0, 0, os.POSIX_FADV_DONTNEED)  # odczyt ma isc z dysku, a nie z pamieci
        with open(p, 'rb') as f:
            zle = any(f.read(1 << 20) != i.to_bytes(4, 'big') + wzor[4:] for i in range(ile))
    except OSError as e:
        raise Blad('Nie można zapisywać na dysku: %s.' % (e.strerror or e))
    finally:
        if os.path.exists(p):
            os.unlink(p)
    if zle:
        raise Blad('Dysk zapisuje dane z błędami. Użyj innego dysku albo kabla.')
