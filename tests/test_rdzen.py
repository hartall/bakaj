"""Testy bakaj/core i bakaj/storage oraz pilnowanie zaleznosci miedzy modulami."""
import json, os, sqlite3, stat, sys, tempfile, threading, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import zaleznosci
from bakaj.core import dns
from bakaj.core.bledy import Blad
from bakaj.core.polaczenia import lokalne
from bakaj.core.wideo import wideo
from bakaj.storage import bazy, jsony


class Rdzen(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = t.name

    def test_zaleznosci(self):
        self.assertEqual(zaleznosci.sprawdz()[0], [])

    def test_zaleznosci_wykrywaja_bledy(self):
        for n, t in {'a.py': 'import b\ndef f():\n    return b.nie_ma + literowka\n', 'b.py': 'def g():\n    import a\n    return a.f()\n',
                     'bakaj/core/c.py': 'import b\n', 'bakaj/api/d.py': 'import b\n', 'bakaj/services/e.py': 'from bakaj.api import d\n',
                     'f.py': 'from bakaj.api import d\n'}.items():
            p = os.path.join(self.t, *n.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'w') as f:
                f.write(t)
        w = '\n'.join(zaleznosci.sprawdz(self.t)[0])
        self.assertNotIn('bakaj.api.d nie moze', w)  # api moze korzystac z modulow obok panel.py
        for x in ('bakaj.services.e nie moze importowac bakaj.api.d', 'f nie moze importowac bakaj.api.d', 'b nie ma nie_ma', 'nieznana nazwa literowka', 'kolo zaleznosci: a, b', 'bakaj.core.c nie moze importowac b'):
            self.assertIn(x, w)

    def test_json(self):
        p = os.path.join(self.t, 'a.json')
        self.assertEqual(jsony.wczytaj(p, {}), {})
        with self.assertRaises(FileNotFoundError):
            jsony.wczytaj(p)
        jsony.zapisz(p, {'ż': [1, None]})
        self.assertEqual(jsony.wczytaj(p), {'ż': [1, None]})
        with self.assertRaises(TypeError):
            jsony.zapisz(p, {'x': object()})
        self.assertEqual(jsony.wczytaj(p), {'ż': [1, None]}, 'nieudany zapis nie moze zepsuc pliku')

    def test_json_tajny(self):
        p = os.path.join(self.t, 'nowy', 'haslo.json')
        for d in ({'a': 1}, {'a': 2}):
            with open(p + '.tmp', 'w') if os.path.isdir(os.path.dirname(p)) else open(os.devnull) as f:  # resztka po przerwanym zapisie
                pass
            jsony.zapisz_tajne(p, d)
            self.assertEqual(jsony.wczytaj(p), d)
        self.assertEqual(os.listdir(os.path.dirname(p)), ['haslo.json'])
        if os.name != 'nt':
            self.assertEqual(stat.S_IMODE(os.stat(p).st_mode), 0o600)

    def test_bazy(self):
        p, blok = os.path.join(self.t, 'a.db'), threading.RLock()
        with bazy.polaczenie(p, blok) as b:
            b.execute('CREATE TABLE x (a)')
            b.execute('INSERT INTO x VALUES (1)')
        with self.assertRaises(ValueError):
            with bazy.polaczenie(p, blok) as b:
                b.execute('INSERT INTO x VALUES (2)')
                raise ValueError
        b = bazy.do_odczytu(p)
        self.assertEqual([w['a'] for w in b.execute('SELECT a FROM x')], [1])
        with self.assertRaises(sqlite3.OperationalError):
            b.execute('DELETE FROM x')
        b.close()

    def test_wideo(self):
        for n, ile in {'film.mkv': 1000, 'sample.mkv': 900, 'mini.avi': 10, 'opis.txt': 5000, 'Extras/dodatek.mkv': 1000}.items():
            p = os.path.join(self.t, *n.split('/'))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb') as f:
                f.write(b'x' * ile)
        self.assertEqual([os.path.basename(x) for x in wideo(self.t)], ['film.mkv'])

    def test_nazwa_z_dns(self):
        import struct
        from unittest import mock
        nazwa = b'\x03tv5\x03dom\x00'
        odp = {'10.0.0.1': lambda q: q[:2] + b'\x81\x80' + struct.pack('>4H', 1, 2, 0, 0) + q[12:]  # najpierw CNAME, potem PTR ze skrotem nazwy
               + b'\xc0\x0c' + struct.pack('>HHIH', 5, 1, 60, 2) + b'\xc0\x0c' + b'\xc0\x0c' + struct.pack('>HHIH', 12, 1, 60, len(nazwa)) + nazwa,
               '10.0.0.2': lambda q: q[:2] + b'\x81\x83' + struct.pack('>4H', 1, 0, 0, 0) + q[12:],
               '10.0.0.3': lambda q: q[:2] + b'\x81\x80' + struct.pack('>4H', 1, 1, 0, 0) + q[12:] + b'\xc0'}

        class Gniazdo(mock.MagicMock):
            def __enter__(self):
                return self

            def connect(self, a):
                self.kto = a[0]

            def send(self, q):
                self.q = q

            def recv(self, n):
                if self.kto not in odp:
                    raise TimeoutError
                return odp[self.kto](self.q)
        with mock.patch('socket.socket', lambda *a: Gniazdo()):
            for serwery, wynik in ((['10.0.0.1'], 'tv5.dom'), (['10.0.0.2', '10.0.0.1'], ''), (['10.0.0.3', '10.0.0.1'], 'tv5.dom'), (['10.0.0.9', '10.0.0.1'], 'tv5.dom'), ([], '')):
                self.assertEqual(dns.nazwa_wstecz('192.168.0.5', serwery), wynik, serwery)

    def test_klucz_nie_idzie_za_przekierowaniem(self):
        import http.server, urllib.error
        byly = []

        class S(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                byly.append(self.path)
                self.send_response(302 if self.path == '/a' else 200)
                self.send_header('Location', '/b')
                self.end_headers()

            def log_message(self, *a):
                pass
        s = http.server.HTTPServer(('127.0.0.1', 0), S)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        with self.assertRaises(urllib.error.HTTPError) as e:
            lokalne().open('http://127.0.0.1:%d/a' % s.server_port, timeout=5)
        e.exception.close()
        self.assertEqual(byly, ['/a'])



class Dzwiek(unittest.TestCase):
    def test_film_czeka_na_wolny_dzwiek(self):
        import telewizor
        with tempfile.TemporaryDirectory() as t:
            self.assertTrue(telewizor._wolna('hdmi', t))  # brak informacji nie wstrzymuje filmu
            os.makedirs(t + '/hdmi/pcm0p/sub0')

            def stan(s):
                with open(t + '/hdmi/pcm0p/sub0/status', 'w') as f:
                    f.write(s)
            stan('state: RUNNING\n')
            self.assertFalse(telewizor._wolna('hdmi', t, .3))
            z = threading.Timer(.4, stan, ['closed\n'])
            z.start()
            self.assertTrue(telewizor._wolna('hdmi', t, 5))
            z.join()


class Waluty(unittest.TestCase):
    def setUp(self):
        import waluty
        self.w = waluty
        waluty.dane.clear(), waluty.proby.clear()
        self.pytania = []

    def odpowiedz(self, adres):
        self.pytania.append(adres)
        if 'nbp.pl' in adres:
            kody = {k for na in self.w.PARY.values() for k in na} - set(self.w.KRYPTO)
            return [{'effectiveDate': d, 'rates': [{'code': k, 'mid': {'EUR': e, 'USD': 4.0}.get(k, 1.0)} for k in kody]}
                    for d, e in (('2026-12-28', 4.4), ('2026-12-18', 9.9), ('2026-12-21', 4.0), ('2026-12-22', 1.0))]
        return [{'id': 'bitcoin', 'current_price': 200000, 'price_change_percentage_7d_in_currency': -7.87}, {'id': 'solana', 'current_price': 5, 'price_change_percentage_7d_in_currency': None}]

    def test_zmiana_z_7_dni(self):
        with mock.patch.object(self.w, '_json', self.odpowiedz):
            k = self.w.waluty({'pary': ['EUR-PLN', 'EUR-USD', 'CHF-PLN']})['kursy']
            self.assertEqual(k['EUR-PLN'], {'kurs': 4.4, 'zmiana': 10.0})
            self.assertEqual((round(k['EUR-USD']['kurs'], 2), k['EUR-USD']['zmiana'], k['CHF-PLN']['zmiana']), (1.1, 10.0, 0.0))
            self.assertEqual(len(self.pytania), 1)  # gielda tylko wtedy, gdy wybrano kryptowalute
            self.assertEqual(self.w.waluty({'pary': ['BTC-USD', 'SOL-USD']})['kursy'], {'BTC-USD': {'kurs': 200000.0, 'zmiana': -7.9}})
            self.w.waluty({'pary': ['BTC-USD']})
            self.assertEqual(len(self.pytania), 2)

    def test_awaria_zrodla(self):
        def awaria(adres):
            if 'nbp' in adres:
                raise OSError
            return self.odpowiedz(adres)
        with mock.patch.object(self.w, '_json', awaria):
            self.assertEqual(list(self.w.waluty({'pary': ['EUR-PLN', 'BTC-PLN']})['kursy']), ['BTC-PLN'])
            with self.assertRaises(Blad):
                self.w.waluty({})

    def test_zle_pary(self):
        with mock.patch.object(self.w, '_json', self.odpowiedz):
            for p in ([], ['X'], ['PLN-PLN'], ['-PLN'], [1], 'EUR-PLN', ['EUR-PLN'] * 4, None, {}):
                with self.assertRaises(Blad, msg=repr(p)):
                    self.w.waluty({'pary': p})
        self.assertEqual(self.pytania, [])

    def test_strona_ma_te_same_pary(self):
        import re
        with open(os.path.join(KORZEN, 'web', 'shared', 'features', 'waluty.js'), encoding='utf-8') as f:
            t = f.read()
        krypto = tuple(re.findall(r"'(\w+)'", re.search(r"KRYPTO=\[(.*?)\]", t)[1]))
        self.assertEqual(krypto, tuple(self.w.KRYPTO))
        for na, i in (('PLN', 0), ('USD', 1)):
            self.assertEqual(tuple(re.findall(r"'(\w+)'", re.findall(r"dolarach','USD',\[(.*?)\]|złotych','PLN',\[(.*?)\]", t)[i][1 - i])) + krypto, self.w.PARY[na])


if __name__ == '__main__':
    unittest.main()
