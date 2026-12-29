"""Testy aktualizatora: python -B -m unittest discover -s tests -v

Instalacje sprawdza prawdziwy kod aktualizuj.py na malym panelu zastepczym (HTTPS, osobny proces).
Zastapione sa tylko systemctl i, poza Linuksem, moduly systemowe, ktorych tam nie ma. Nic nie laczy sie z Raspberry Pi.
"""
import io, os, shutil, socket, subprocess, sys, tarfile, tempfile, types, unittest, zipfile
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PANEL = os.path.join(KORZEN, 'panel')
DANE = tempfile.mkdtemp(prefix='bakaj-test-')
os.environ.update(PANEL_DANE=DANE, PANEL_TAJNE=DANE, XDG_RUNTIME_DIR=DANE)
unittest.addModuleCleanup(shutil.rmtree, DANE, True)
sys.path[:0] = [PANEL, os.path.join(KORZEN, 'tools')]
if os.name == 'nt':
    for m in ('fcntl', 'pwd', 'grp', 'termios', 'resource'):
        sys.modules.setdefault(m, types.ModuleType(m))
    if not hasattr(os, 'getuid'):
        os.getuid = lambda: 1000

import aktualizacja, aktualizuj
import sprawdz as kontrola
from bakaj.core.bledy import Blad
from bakaj.storage import jsony

PRZEGLADARKA = next((p for p in map(shutil.which, kontrola.PRZEGLADARKI) if p), None)
OPENSSL = shutil.which('openssl') or shutil.which(r'C:\Program Files\Git\usr\bin\openssl.exe')

ZASTEPCZY = '''import http.server, os, ssl, types
PORT = %(port)d
TU = os.path.dirname(os.path.abspath(__file__))
GET, POST = {'a': 1}, {'a': 1}
jezyk = types.SimpleNamespace(strona=lambda p: open(p, 'rb').read())
class Strona(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        kod, b = (%(api)d, b'{}') if self.path.startswith('/api/') else (200, open(os.path.join(TU, 'panel.html'), 'rb').read())
        self.send_response(kod); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
if __name__ == '__main__':
    %(start)s
    s = http.server.ThreadingHTTPServer(('127.0.0.1', PORT), Strona)
    c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); c.load_cert_chain(os.environ['TEST_CERT'])
    s.socket = c.wrap_socket(s.socket, server_side=True); s.serve_forever()
'''


def html(skrypt="let a=1"):
    return ('<!doctype html><script>%s</script>' % skrypt + ' ' * 1200 + '</html>').encode()


def tar(pliki):
    o = io.BytesIO()
    with tarfile.open(fileobj=o, mode='w:gz') as t:
        for n, b in pliki.items():
            i = tarfile.TarInfo(n)
            i.size = len(b)
            t.addfile(i, io.BytesIO(b))
    return o.getvalue()


def wpisz(folder, pliki):
    for n, b in pliki.items():
        p = aktualizuj.gdzie(folder, n)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(b if isinstance(b, bytes) else b.encode())


def zawartosc(folder):
    return {os.path.relpath(os.path.join(d, n), folder).replace(os.sep, '/'): aktualizuj.czytaj(os.path.join(d, n))
            for d, _, nn in os.walk(folder) for n in nn if '__pycache__' not in d}


class Paczka(unittest.TestCase):
    def test_paczka_z_panelu_wraca_bez_roznic(self):
        b = aktualizacja.paczka()
        p = aktualizacja.rozpakuj(b)
        self.assertLess(len(b), aktualizacja.MAKS_PACZKI)
        self.assertIn('telewizor.lua', p)
        self.assertEqual({n for n in p if n.startswith('assets/')}, {'assets/' + n for n in os.listdir(os.path.join(PANEL, 'assets'))})
        self.assertEqual(aktualizacja.porownaj(p), ([], [], []))
        aktualizacja.sprawdz_kod({n: x for n, x in p.items() if n not in aktualizacja.ADMIN})

    def test_dane_uzytkownika_i_obce_pliki_sa_pomijane(self):
        obce = ['x/tagi.json', 'x/tmdb.key', 'x/qBittorrent/a.py', 'x/kolejka/b.py', 'x/assets/../c.py', 'x/bakaj/../../d.py', 'x/bakaj/a.json', 'x/assets/a.exe', 'e.py']
        p = aktualizacja.rozpakuj(tar({'x/panel.py': b'', 'x/panel.html': html(), **{n: b'1' for n in obce}}))
        self.assertEqual(set(p), {'panel.py', 'panel.html'})

    def test_foldery_i_konce_wierszy(self):
        o = io.BytesIO()
        with zipfile.ZipFile(o, 'w') as z:
            for n, b in {'panel.py': b'a=1\r\n', 'panel.html': html(), 'assets/a.webp': b'\r\n\0', 'bakaj/core/panel.py': b'b=1\r\n'}.items():
                z.writestr(n, b)
        p = aktualizacja.rozpakuj(o.getvalue())
        self.assertEqual((p['panel.py'], p['assets/a.webp'], p['bakaj/core/panel.py']), (b'a=1\n', b'\r\n\0', b'b=1\n'))

    def test_dwa_panele_i_brak_panelu(self):
        for pliki in ({'a/panel.py': b'', 'b/panel.py': b''}, {'a/inny.py': b''}):
            with self.assertRaises(Blad):
                aktualizacja.rozpakuj(tar(pliki))
        with self.assertRaises(Blad):
            aktualizacja.rozpakuj(b'to nie jest archiwum')

    def test_brak_grafiki_zly_python_i_zajete_nazwy(self):
        dobre = {'panel.py': b'', 'panel.html': html()}
        for zle in ({'panel.html': html('"/assets/nie-ma-mnie.webp"')}, {'bakaj/core/a.py': b'def ('}, {'json.py': b''}, {'bakaj.py': b''}):
            with self.assertRaises(Blad, msg=str(zle)):
                aktualizacja.sprawdz_kod({**dobre, **zle})
        aktualizacja.sprawdz_kod(dobre)

    def test_film_na_telewizorze_blokuje_instalacje(self):
        with mock.patch.object(aktualizacja.telewizor, 'stan', return_value={'gra': True}), mock.patch.object(aktualizacja.subprocess, 'run') as run:
            with self.assertRaisesRegex(Blad, 'trwa film'):
                aktualizacja.wgraj({'id': 'x'}, lambda: None, lambda: False, lambda: '')
            run.assert_not_called()


class ZGithuba(unittest.TestCase):
    """Pobieranie z udawanego GitHuba: kroki, log, anulowanie i to, ze bez hasla nic nie rusza."""
    def setUp(self):
        t = tempfile.mkdtemp(dir=DANE)
        nowa = {**{n: aktualizuj.czytaj(aktualizuj.gdzie(PANEL, n)) for n in aktualizuj.wszystkie(PANEL)}, 'nowy.py': b'x = 1\n'}
        self.numer, self.paczka = aktualizacja.wersja(PANEL), tar(nowa)
        self.wydanie = {'wersja': self.numer, 'rozmiar': len(self.paczka)}
        self.kroki, self.stoj, self.run = [], None, mock.Mock(return_value=types.SimpleNamespace(returncode=0, stderr=''))
        def pobierz(postep):
            postep(0, len(self.paczka))
            self.kroki.append(aktualizacja.wynik())
            if self.stoj:
                self.stoj()
            postep(len(self.paczka), len(self.paczka))
            return self.numer, self.paczka
        watek = lambda target, args, daemon: types.SimpleNamespace(start=lambda: target(*args))
        for m in (mock.patch.multiple(aktualizacja, KATALOG=t, NOWE=os.path.join(t, 'nowe'), KOPIE=os.path.join(t, 'kopie'), WYNIK=os.path.join(t, 'wynik.json')),
                  mock.patch.object(aktualizacja.wydania, 'stan', lambda: {'repo': 'a/b', 'wydanie': self.wydanie}), mock.patch.object(aktualizacja.wydania, 'pobierz', pobierz),
                  mock.patch.object(aktualizacja.telewizor, 'stan', return_value={'gra': False}), mock.patch.object(aktualizacja.subprocess, 'run', self.run),
                  mock.patch.object(aktualizacja, 'threading', types.SimpleNamespace(Thread=watek))):
            m.start()
            self.addCleanup(m.stop)

    def start(self, haslo=lambda: None, **d):
        return aktualizacja.z_githuba({'wersja': self.numer, **d}, haslo, lambda: '', lambda: 'kopia-ustawien')

    def test_pobranie_i_przekazanie(self):
        nr = self.start()['nr']
        self.assertEqual([(k['krok'], k['stan'], k['anuluj'], k['nr']) for k in self.kroki], [('pobieranie', 'trwa', True, nr)])
        w = aktualizacja.wynik()
        self.assertEqual((w['stan'], w['krok'], w['nr'], w['anuluj'], w['zrodlo']), ('trwa', 'weryfikacja', nr, False, 'github'))
        self.assertGreaterEqual(len(w['log']), 4)
        self.run.assert_called_once()
        with self.assertRaisesRegex(Blad, 'jeszcze trwa'):
            self.start()

    def test_zle_haslo_i_inna_wersja_niczego_nie_pobieraja(self):
        def haslo():
            raise Blad('Złe hasło')
        for d, h in (({}, haslo), ({'wersja': '9.9.9'}, lambda: None)):
            with self.assertRaises(Blad):
                self.start(h, **d)
        self.assertEqual((self.kroki, aktualizacja.wynik()), ([], {}))

    def test_anulowanie(self):
        self.stoj = lambda: aktualizacja.anuluj({})
        self.start()
        self.assertEqual(aktualizacja.wynik(), {})
        self.run.assert_not_called()
        with self.assertRaisesRegex(Blad, 'nie można już'):
            aktualizacja.anuluj({})

    def test_blad_pobierania_zostaje_w_wyniku(self):
        def stoj():
            raise Blad('Pobrana paczka jest uszkodzona albo zmieniona. Nic nie zmieniono.')
        self.stoj = stoj
        nr = self.start()['nr']
        w = aktualizacja.wynik()
        self.assertEqual((w['stan'], w['krok'], w['nr'], w['log'][-1]['tekst']), ('blad', 'pobieranie', nr, w['tekst']))
        self.run.assert_not_called()


class Usluga(aktualizuj.Aktualizacja):
    """systemctl zastapiony zwyklym procesem; krotsze czekanie, zeby testy nie trwaly dlugo."""
    proces = None

    def systemctl(self, co, *a):
        if co == 'show':
            zyje = self.proces and self.proces.poll() is None
            return types.SimpleNamespace(returncode=0, stdout=str(self.proces.pid if zyje else 0))
        if co in ('restart', 'stop') and self.proces:
            self.proces.kill()
            self.proces.wait()
        if co == 'restart':
            self.proces = subprocess.Popen([sys.executable, '-B', os.path.join(self.tu, 'panel.py')], stderr=subprocess.DEVNULL)
        return types.SimpleNamespace(returncode=0, stdout='')

    def dziala(self, sekund=20):
        return super().dziala(sekund)


@unittest.skipUnless(OPENSSL and PRZEGLADARKA, 'potrzebne openssl i Edge, Chrome albo Chromium')
class Instalacja(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cert = os.environ['TEST_CERT'] = os.path.join(DANE, 'test.pem')
        subprocess.run([OPENSSL, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '//CN=localhost' if os.name == 'nt' else '/CN=localhost',
                        '-keyout', cert, '-out', cert + '.crt'], check=True, capture_output=True)
        with open(cert, 'ab') as f:
            f.write(aktualizuj.czytaj(cert + '.crt'))

    def setUp(self):
        self.t = tempfile.mkdtemp(dir=DANE)
        self.tu, self.nowe, self.kat = (os.path.join(self.t, n) for n in ('tu', 'nowe', 'kat'))
        for p in (self.tu, self.nowe, self.kat):
            os.mkdir(p)
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        wpisz(self.tu, {'panel.py': self.panel(), 'panel.html': html(), 'assets/logo.webp': b'stare', 'telewizor.lua': 'a=1', 'akt-root.py': 'x=1',
                        'tagi.json': '{}', 'qBittorrent/dane.py': 'moje'})
        self.przed = zawartosc(self.tu)
        self.a = Usluga(self.tu, self.nowe, self.kat, 'test')
        self.a.restart()
        self.addCleanup(self.a.systemctl, 'stop')
        which = shutil.which
        p = mock.patch.object(aktualizuj.shutil, 'which', lambda n, *a, **k: PRZEGLADARKA if n == 'chromium' else which(n, *a, **k))
        p.start()
        self.addCleanup(p.stop)

    def panel(self, api=401, start='pass'):
        return ZASTEPCZY % {'port': self.port, 'api': api, 'start': start}

    def wykonaj(self, pliki):
        wpisz(self.nowe, pliki)
        kod = self.a.wykonaj()
        return kod, jsony.wczytaj(os.path.join(self.kat, 'wynik.json'), {})

    def test_dobra_wersja_z_folderami(self):
        nowe = {'panel.py': self.panel() + '# nowa\n', 'panel.html': html('let b=2'), 'assets/logo.webp': b'\r\nnowe', 'assets/nowy.webp': b'1',
                'bakaj/__init__.py': '', 'bakaj/core/pliki.py': 'x=1', 'telewizor.lua': 'a=2', 'akt-root.py': 'x=2'}
        jsony.zapisz(os.path.join(self.kat, 'wynik.json'), {'nr': 'abc', 'z': '1', 'na': '2', 'log': [{'t': 1, 'tekst': 'Pobrano'}]})
        self.a.w = Usluga(self.tu, self.nowe, self.kat, 'test').w
        kod, w = self.wykonaj(nowe)
        self.assertEqual((kod, w['stan']), (0, 'ok'), w)
        self.assertEqual((w['nr'], w['z'], w['na'], w['krok'], len(w['log'])), ('abc', '1', '2', 'restart', 6), w)
        po = zawartosc(self.tu)
        for n, b in nowe.items():
            if n != 'akt-root.py':
                self.assertEqual(po[n], b if isinstance(b, bytes) else b.encode(), n)
        for n in ('akt-root.py', 'tagi.json', 'qBittorrent/dane.py'):
            self.assertEqual(po[n], self.przed[n], n)
        kopia = os.path.join(self.a.kopie, os.listdir(self.a.kopie)[0])
        self.assertEqual(zawartosc(kopia), {n: self.przed[n] for n in ('panel.py', 'panel.html', 'assets/logo.webp', 'telewizor.lua')})

    def test_usuwa_tylko_pliki_z_listy(self):
        wpisz(self.tu, {'diagnoza.py': 'x=1', 'moj.py': 'x=2', 'bakaj/stary/a.py': 'x=3', 'bakaj/core/b.py': 'x=4'})
        lista = "import nie_ma_takiego\nUSUNIETE = ('diagnoza.py', 'bakaj/stary/a.py', 'bakaj/core/b.py', 'tagi.json', 'akt-root.py', '../x.py', 'nie_ma.py')\n"
        kod, w = self.wykonaj({'panel.py': self.panel() + '# nowa\n', 'panel.html': html('let b=2'), 'aktualizuj.py': lista, 'bakaj/core/b.py': 'x=5'})
        self.assertEqual((kod, w['stan']), (0, 'ok'), w)
        po = zawartosc(self.tu)
        self.assertFalse({'diagnoza.py', 'bakaj/stary/a.py'} & set(po))
        self.assertFalse(os.path.exists(os.path.join(self.tu, 'bakaj', 'stary')))
        self.assertEqual([po[n] for n in ('moj.py', 'bakaj/core/b.py', 'tagi.json', 'akt-root.py')], [b'x=2', b'x=5', b'{}', b'x=1'])
        self.assertEqual(zawartosc(os.path.join(self.a.kopie, os.listdir(self.a.kopie)[0]))['diagnoza.py'], b'x=1')

    def test_powrot_przywraca_usuniete_pliki(self):
        wpisz(self.tu, {'diagnoza.py': 'x=1'})
        self.przed = zawartosc(self.tu)
        wpisz(self.nowe, {'aktualizuj.py': "USUNIETE = ('diagnoza.py',)"})
        self.powrot(self.panel(start='raise SystemExit(1)'))

    def test_zepsute_wersje_nie_sa_instalowane(self):
        for nazwa, pliki in {'python': {'panel.py': 'import nie_ma_takiego'}, 'strona': {'panel.py': self.panel(), 'panel.html': html('let a=1;let a=2')}}.items():
            with self.subTest(nazwa):
                pid = self.a.proces.pid
                kod, w = self.wykonaj(pliki)
                self.assertEqual((kod, w['stan']), (1, 'blad'), w)
                self.assertIn('nic nie zmieniono', w['tekst'])
                self.assertEqual(zawartosc(self.tu), self.przed)
                self.assertEqual(self.a.proces.pid, pid, 'panel nie powinien byc restartowany')

    def powrot(self, panel):
        kod, w = self.wykonaj({'panel.py': panel, 'panel.html': html('let c=3'), 'assets/logo.webp': b'zle', 'assets/nowy.webp': b'1', 'bakaj/core/a.py': 'x=1'})
        self.assertEqual((kod, w['stan']), (1, 'cofnieto'), w)
        self.assertEqual(zawartosc(self.tu), self.przed)
        self.assertFalse(os.path.exists(os.path.join(self.tu, 'bakaj')))
        self.assertTrue(self.a.dziala())

    def test_powrot_gdy_nowa_wersja_pada(self):
        self.powrot(self.panel(start='raise SystemExit(1)'))

    def test_powrot_gdy_nowa_wersja_wpuszcza_bez_hasla(self):
        self.powrot(self.panel(api=200))

if __name__ == '__main__':
    unittest.main()
