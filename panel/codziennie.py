#!/usr/bin/env python3
"""Raz dziennie nadaje polskie nazwy nowym folderom z filmami (przez nazwij.py).

Sprawdza foldery docelowe tagow, ktore maja w tagi.json wlaczone "nazwy".
Folder raz sprawdzony jest pamietany po numerze i-wezla, wiec reczna zmiana nazwy
nie zostanie cofnieta. Nic nie jest nadpisywane ani kasowane.
"""
import contextlib, datetime, fcntl, os, re, sys, time
import nazwij
from bakaj.core.sciezki import DYSK, TAGI
from bakaj.core.wideo import wideo
from bakaj.storage.jsony import wczytaj, zapisz  # stare nazwy, uzywa ich kino_ex

TU = os.path.dirname(os.path.abspath(__file__))
STAN = os.path.join(TU, 'codziennie.json')
LOG = os.path.join(TU, 'codziennie.log')
MNT = '/mnt'
STANDARD = re.compile(r'dysk([1-9]\d?)_(rodzic|dziecko|wspolne)(?=[/\\]|$)')
RECZNE = 'reczne'  # nazwe wybral uzytkownik, skan jej nie rusza
DOBRA = re.compile(r'.+ \((19|20)\d\d\)')  # nazwa "Tytul (rok)"
SPOKOJ = 3600  # sekundy bez zmian, zeby nie ruszac kopiowania w toku
PRZERWA = ('brak klucza', 'TMDB odpowiedzial', 'brak polaczenia')


def log(t):
    with open(LOG, 'a', encoding='utf-8') as f:
        f.write('%s %s\n' % (datetime.datetime.now().strftime('%F %T'), t))


@contextlib.contextmanager
def blokada(czekaj=True):
    with open(STAN + '.lock', 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX if czekaj else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def dysk_jest():
    return os.path.ismount(DYSK)


# ---------- kilka dyskow ----------
# Foldery kazdego dysku maja jego numer w nazwie (dysk2_dziecko/filmy), wiec sama sciezka wzgledna wystarcza, zeby znalezc dysk.
# Dziala to takze po podlaczeniu dysku pod inna nazwa. Foldery bez numeru leza na glownym dysku (DYSK).
def numer(rel):
    """Numer dysku ze standardowego folderu, np. 2 dla dysk2_dziecko/filmy. Inny folder: None."""
    m = STANDARD.match(rel)
    return int(m[1]) if m else None


def korzenie():
    """Podlaczone dyski z filmami: glowny i kazdy podlaczony bezposrednio w /mnt."""
    try:
        inne = sorted(e.path for e in os.scandir(MNT) if e.path != DYSK and e.is_dir(follow_symlinks=False) and os.path.ismount(e.path))
    except OSError:
        inne = []
    return [DYSK] + inne


def korzen(rel):
    """Dysk, na ktorym lezy folder. Gdy dysku nie ma: sciezka, ktorej nie da sie utworzyc, zeby nic nie trafilo na inny dysk."""
    n = numer(rel)
    if n is None:
        return DYSK
    for k in korzenie():
        if os.path.isdir(os.path.join(k, re.split(r'[/\\]', rel)[0])):
            return k
    return DYSK if n == 1 else os.path.join(MNT, '.brak', 'dysk%d' % n)


def pelna(rel):
    return os.path.normpath(os.path.join(korzen(rel), rel))


def podlaczony(rel):
    return os.path.isdir(korzen(rel))


def wzgledna(p):
    for k in korzenie()[1:]:
        if p.startswith(k + os.sep) and numer(os.path.relpath(p, k)):
            return os.path.relpath(p, k)
    return os.path.relpath(p, DYSK)


def nr(p, st=None):
    """Numer i-wezla jako tekst. Na kolejnych dyskach z numerem dysku, bo dwa dyski moga miec te same numery."""
    i, n = str((st or os.lstat(p)).st_ino), numer(wzgledna(p))
    return i if n in (None, 1) else '%s-d%d' % (i, n)


def z_jellyfina(p):
    """Sciezka z Jellyfina na sciezke na dysku: /media to glowny dysk, /dyski to caly folder /mnt."""
    return MNT + p[len('/dyski'):] if p.startswith('/dyski/') else DYSK + p[len('/media'):]


def do_jellyfina(p):
    if p == DYSK or p.startswith(DYSK.rstrip('/' + os.sep) + os.sep):
        return '/media' + p[len(DYSK):].replace(os.sep, '/')
    return '/dyski' + p[len(MNT):].replace(os.sep, '/')


def foldery():
    return sorted({t['cel'] for t in wczytaj(TAGI).values() if t['nazwy']})


def ostatnia_zmiana(p):
    naj = os.lstat(p).st_ctime
    for d, kat, pliki in os.walk(p):
        for n in kat + pliki:
            naj = max(naj, os.lstat(os.path.join(d, n)).st_ctime)
    return naj


def pozycje(d):
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if n[0] in '.@#' or os.path.islink(p):
            continue
        if os.path.isdir(p) or re.search(nazwij.WIDEO, n, re.I):
            yield n, p


def zmien(d, n, p, nowa):
    cel = os.path.join(d, nowa)
    if os.path.lexists(cel):
        raise nazwij.Niepewne('istnieje juz: ' + nowa)
    if os.path.isdir(p):
        os.rename(p, cel)
        return cel
    rdzen = os.path.splitext(n)[0]
    razem = [x for x in os.listdir(d) if (x == n or x.startswith(rdzen + '.') or
             re.fullmatch(re.escape(rdzen) + r'-\w+\.(jpg|jpeg|png|webp|nfo)', x, re.I)) and os.path.isfile(os.path.join(d, x))]
    os.mkdir(cel)
    for x in razem:
        os.rename(os.path.join(d, x), os.path.join(cel, x))
    return cel


def kilka_filmow(p):
    return os.path.isdir(p) and len(wideo(p)) > 1


def zapamietaj(stan, f):
    """Obecna zawartosc folderu f uznaje za gotowa."""
    d, ile = pelna(f), 0
    for _, p in pozycje(d):
        ile += 1
        stan.setdefault(nr(p), 'gotowe')
    log('WŁĄCZONO polskie nazwy w %s. Pozycje, które już tam były, skan pomija: %d' % (f, ile))
    stan['_foldery'] = sorted(set(stan.get('_foldery', [])) | {f})


def nowe_foldery(lista):
    """Wywoluje panel, gdy wlaczono nazwy dla folderow, ktorych skrypt dotad nie sprawdzal."""
    with blokada():
        stan = wczytaj(STAN, {})
        for f in lista:
            if f not in stan.get('_foldery', []):
                zapamietaj(stan, f)
        zapisz(STAN, stan)


def przebieg(pisz=lambda tekst, i=0, n=0: None, spokoj=None, rodzaj='codzienny'):
    """pisz(tekst, i, n) dostaje postep. Zwraca (czy sie udalo, opis)."""
    spokoj = SPOKOJ if spokoj is None else spokoj
    with blokada():
        if not dysk_jest():
            log('BLAD: dysk nie jest podlaczony')
            return False, 'Dysk nie jest podłączony.'
        stan = wczytaj(STAN, {})
        nowy, zmienione, swieze, przerwa, nowe = {'_foldery': []}, [], 0, None, []
        wszystkie = bledy = 0
        for f in foldery():
            if not podlaczony(f):  # zapamietane nazwy z tego dysku zostaja do jego powrotu
                nowy.update({k: v for k, v in stan.items() if k != '_foldery' and k.endswith('-d%s' % numer(f))})
                nowy['_foldery'] += [f] if f in stan.get('_foldery', []) else []
                log('POMINIETO %s: dysk nie jest podlaczony' % f)
                pisz('%s: dysk nie jest podłączony, pomijam' % f)
                continue
            d = pelna(f)
            if not os.path.isdir(d):
                log('BLAD: brak folderu ' + d)
                pisz('%s: brak folderu, pomijam' % f)
                continue
            if f not in stan.get('_foldery', []):
                zapamietaj(stan, f)
            nowy['_foldery'].append(f)
            ile = przedtem = len(nowe)
            for n, p in pozycje(d):
                ile += 1
                wszystkie += 1
                k = nr(p)
                wpis = stan.get(k)
                if wpis:
                    nowy[k] = wpis
                if wpis not in ('gotowe', RECZNE) or (wpis == 'gotowe' and not DOBRA.fullmatch(n)):
                    nowe.append((f, d, n, p, k, wpis))
            pisz('%s: pozycji %d, do sprawdzenia %d' % (f, ile - przedtem, len(nowe) - przedtem))
        for i, (f, d, n, p, k, wpis) in enumerate(nowe, 1):
            if not os.path.lexists(p):  # napisy przeniesione razem z filmem
                continue
            try:
                if time.time() - ostatnia_zmiana(p) < spokoj:
                    swieze += 1
                    pisz('%s/%s: zbyt świeże, czeka' % (f, n), i, len(nowe))
                    log('CZEKA w %s: %s: zmieniony niedawno, może się jeszcze kopiować' % (f, n))
                    continue
                if kilka_filmow(p):
                    raise nazwij.Niepewne('w folderze jest kilka filmów')
                nowa = nazwij.nowa_nazwa(n)
                if nowa != n:
                    p = zmien(d, n, p, nowa)
                    zmienione.append('%s: %s → %s' % (f, n, nowa))
                    log('ZMIENIONO w %s: "%s" -> "%s"' % (f, n, nowa))
                    pisz('ZMIENIONO ' + zmienione[-1], i, len(nowe))
                else:
                    pisz('%s/%s: nazwa już poprawna' % (f, n), i, len(nowe))
                nowy.pop(k, None)
                nowy[nr(p)] = 'gotowe'
            except nazwij.Niepewne as e:
                if str(e).startswith(PRZERWA):
                    log('PRZERWANO, sprobuje nastepnym razem: %s' % e)
                    przerwa = str(e)
                    break
                opis = '%s: %s' % (n, e)
                log('BEZ ZMIAN w %s: %s' % (f, opis))
                pisz('%s/%s: bez zmian (%s)' % (f, n, e), i, len(nowe))
                nowy[k] = opis
            except OSError as e:
                bledy += 1
                log('BLAD w %s: %s: %s' % (f, n, e.strerror))
                pisz('%s/%s: BŁĄD, %s' % (f, n, e.strerror), i, len(nowe))
        zapisz(STAN, nowy)
    opis = 'Zmienione nazwy: %d.' % len(zmienione)
    if swieze:
        opis += ' Zbyt świeże, poczekają: %d.' % swieze
    nieudane = sum(1 for k, v in nowy.items() if k != '_foldery' and v not in ('gotowe', RECZNE))
    log('SKAN %s%s: wszystkich %d, do sprawdzenia %d, zmienione %d, bez pewnego tytułu %d, zbyt świeże %d, błędy %d' % (
        rodzaj, ' PRZERWANY' if przerwa else '', wszystkie, len(nowe), len(zmienione), nieudane, swieze, bledy))
    if nieudane:
        opis += ' Bez pewnego tytułu: %d.' % nieudane
    opis = '\n'.join([opis] + ['  ' + z for z in zmienione])
    if przerwa:
        return False, 'Przerwano: %s.\n%s' % (przerwa, opis)
    return True, opis

if __name__ == '__main__':
    ok, tekst = przebieg()
    print(tekst)
    try:
        import biblioteka
        biblioteka.skan('codzienny')
    except Exception as e:
        log('BLAD: nie udalo sie sprawdzic duplikatow: %s' % e)
    sys.exit(0 if ok else 1)
