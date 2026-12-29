"""Okna instalatora (whiptail) i uruchamianie polecen. Caly wynik polecen trafia do dziennika, a na ekran krotki opis."""
import os, re, shutil, subprocess, threading, time

LOG = os.path.expanduser('~/bakaj-instalacja.log')
TYTUL = 'BAKAJ'
SRODOWISKO = {**os.environ, 'LC_ALL': 'C.UTF-8', 'DEBIAN_FRONTEND': 'noninteractive', 'NEEDRESTART_MODE': 'l'}


class Blad(Exception):
    """Blad z trescia dla uzytkownika."""


class Koniec(Exception):
    """Uzytkownik przerwal instalacje."""


def log(t):
    with open(os.open(LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), 'a', encoding='utf-8', errors='replace') as f:
        f.write(t.rstrip('\n') + '\n')


# ---------- pasek postepu ----------
class Pasek:
    """Jeden pasek calej instalacji w ostatnim wierszu ekranu. Rysuje go watek, wiec czas plynie takze wtedy, gdy polecenie nic nie wypisuje."""
    def __init__(self):
        self.blok = threading.RLock()
        self.czynny, self.widac = False, False
        self.od, self.do, self.czesc, self.opis, self.szczegol, self.start, self.zakres = 0, 0, 0, '', '', 0, (0, 0)

    def krok(self, od, do, opis):
        """Krok zajmuje na pasku miejsce od..do (w procentach)."""
        with self.blok:
            self.od, self.do, self.czesc, self.opis, self.szczegol, self.start, self.zakres = od, do, 0, opis, '', time.monotonic(), (0, 0)
            if not self.czynny:
                self.czynny = True
                threading.Thread(target=self._petla, daemon=True).start()

    def praca(self, opis, od=0, do=0):
        """Nowa czynnosc w kroku: licznik czasu od zera. od..do: jaka czesc kroku zajmuje (0-1)."""
        with self.blok:
            self.opis, self.szczegol, self.start = opis, '', time.monotonic()
            self.czesc, self.zakres = max(self.czesc, od), (od, do)

    def ile(self, ulamek, szczegol=''):
        """Postep biezacej czynnosci (0-1); pasek nigdy sie nie cofa."""
        with self.blok:
            a, b = self.zakres
            self.czesc, self.szczegol = max(self.czesc, a + (b - a) * min(1, max(0, ulamek))), szczegol

    def koniec(self):
        with self.blok:
            self.czynny = False
            self.zetrzyj()

    def wiersz(self, szer, obrot=0):
        p = self.od + (self.do - self.od) * self.czesc
        t = int(time.monotonic() - self.start)
        pelne = int(p / 100 * 24)
        poczatek, czas = '%s [%s%s] %3d%%  ' % ('|/-\\'[obrot % 4], '#' * pelne, '.' * (24 - pelne), p), '  %d:%02d' % (t // 60, t % 60)
        opis = self.opis + (': ' + self.szczegol if self.szczegol else '')
        miejsce = max(8, szer - 1 - len(poczatek) - len(czas))
        return poczatek + (opis if len(opis) <= miejsce else opis[:miejsce - 3] + '...') + czas

    def zetrzyj(self):
        if self.widac:
            print('\r\033[K', end='', flush=True)
            self.widac = False

    def _petla(self):
        i = 0
        while True:
            with self.blok:
                if not self.czynny:
                    return
                print('\r\033[K' + self.wiersz(shutil.get_terminal_size((80, 24)).columns, i), end='', flush=True)
                self.widac = True
            i += 1
            time.sleep(.25)


pasek = Pasek()


def postep_apt(l):
    """Wiersz z APT::Status-Fd: dlstatus:3:12.5:Pobieranie... albo pmstatus:samba:40.1:Rozpakowywanie..."""
    m = re.match(r'(dl|pm)status:([^:]*(?::[a-z0-9]+)?):([\d.]+):(.*)', l)
    if not m:
        return None
    p = float(m[3]) / 100
    return (p * .4, 'pobieranie %d%%' % (p * 100)) if m[1] == 'dl' else (.4 + p * .6, m[2])


class PostepObrazow:
    """Warstwy obrazow z docker compose pull. Bajtow nie podaje pewnie, wiec licze gotowe warstwy."""
    def __init__(self):
        self.warstwy = {}

    def __call__(self, l):
        m = re.search(r'\b([0-9a-f]{12})\b\W+(.*)', l)
        if not m:
            return None
        s = m[2].lower()
        self.warstwy[m[1]] = max(self.warstwy.get(m[1], 0), 1 if 'pull complete' in s or 'already exists' in s else .6 if 'download complete' in s or 'extracting' in s else 0)
        w = self.warstwy.values()
        return sum(w) / len(w), 'części %d z %d' % (sum(x == 1 for x in w), len(w))


# ---------- polecenia ----------
def sh(*a, root=False, wejscie=None, wolno=False, timeout=1800, opis=None, zakres=(0, 0), tajne=False, postep=None):
    """Zwraca wyjscie polecenia. opis: napis przy pasku, zakres: jaka czesc kroku to zajmuje. postep: funkcja (wiersz) -> (ulamek, szczegol) albo None. tajne: wyjscie nie trafia do dziennika."""
    a = [str(x) for x in a]
    nazwa = a[0]
    log('$ ' + ('sudo ' if root else '') + ' '.join(a))
    if opis:
        pasek.praca(opis, *zakres)
    # limit czasu pilnuje program timeout, bo procesu uruchomionego przez sudo instalator nie moze zatrzymac
    a = ['timeout', '-k', '15', str(timeout), *a]
    if root:
        a = ['sudo', '-n', 'env', 'LC_ALL=C.UTF-8', 'DEBIAN_FRONTEND=noninteractive', 'NEEDRESTART_MODE=l', *a]
    wynik = []
    try:
        # cwd: polecenie nie moze trzymac otwartego folderu, z ktorego uruchomiono instalator
        with subprocess.Popen(a, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', env=SRODOWISKO, cwd='/') as p:
            try:
                p.stdin.write(wejscie or '')
                p.stdin.close()
            except BrokenPipeError:
                pass
            for l in p.stdout:
                wynik.append(l)
                x = postep(l) if postep else None
                if x:
                    pasek.ile(*x)
                elif not tajne:
                    log(l)
            kod = p.wait()
    except OSError:
        raise Blad('Brakuje programu „%s”.' % nazwa)
    if kod == 127:
        raise Blad('Brakuje programu „%s”.' % nazwa)
    if kod in (124, 137):
        raise Blad('Polecenie „%s” trwało zbyt długo.' % nazwa)
    if kod and not wolno:
        ostatnie = [l.rstrip() for l in wynik if l.strip() and not (postep and postep(l))][-3:]
        raise Blad('%s: %s' % (nazwa, '\n'.join(ostatnie)[-400:] or 'błąd %d' % kod))
    return ''.join(wynik)


def udaje_sie(*a, **k):
    try:
        sh(*a, **k)
        return True
    except Blad:
        return False


def pisz(t):
    log(t)
    with pasek.blok:
        pasek.zetrzyj()
        print(t, flush=True)


# ---------- okna ----------
def _okno(*a):
    """(kod, wpisany albo wybrany tekst); 0 to OK, 1 Anuluj, 255 Esc."""
    if not shutil.which('whiptail'):
        raise Blad('Brakuje programu whiptail. Zainstaluj go: sudo apt install whiptail')
    with pasek.blok:  # pasek nie moze rysowac po oknie
        pasek.zetrzyj()
        r = subprocess.run(['whiptail', '--title', TYTUL, *a], stderr=subprocess.PIPE, text=True, encoding='utf-8', env=SRODOWISKO)
    return r.returncode, r.stderr.strip('\n')


def _rozmiar(tekst, lista=0):
    """Whiptail sam zle liczy wysokosc przy zawijaniu, wiec licze ja tutaj."""
    kolumny, wiersze = shutil.get_terminal_size((80, 24))
    szer = max(50, min(78, kolumny - 2))
    wys = sum(max(1, -(-len(l) // (szer - 4))) for l in tekst.split('\n'))
    return str(min(wiersze - 1, wys + 7 + (lista + 1 if lista else 0))), str(szer)


def info(tekst, przycisk='Dalej'):
    w, s = _rozmiar(tekst)
    _okno('--scrolltext', '--ok-button', przycisk, '--msgbox', '--', tekst, w, s)


def pytanie(tekst, tak='Tak', nie='Nie', domyslnie=True):
    w, s = _rozmiar(tekst)
    return _okno('--yes-button', tak, '--no-button', nie, *([] if domyslnie else ['--defaultno']), '--yesno', '--', tekst, w, s)[0] == 0


def wybor(tekst, opcje, anuluj='Przerwij'):
    """opcje: [(klucz, opis)]. Zwraca klucz albo None."""
    w, s = _rozmiar(tekst, len(opcje))
    kod, i = _okno('--notags', '--cancel-button', anuluj, '--menu', '--', tekst, w, s, str(len(opcje)), *[x for n, (_, o) in enumerate(opcje) for x in (str(n), o)])
    return opcje[int(i)][0] if kod == 0 and i.isdigit() else None


def wpisz(tekst, wartosc='', tajne=False):
    """Wpisany tekst albo None po Anuluj."""
    w, s = _rozmiar(tekst, 1)
    kod, t = _okno('--cancel-button', 'Przerwij', '--passwordbox' if tajne else '--inputbox', '--', tekst, w, s, wartosc)
    return t if kod == 0 else None
