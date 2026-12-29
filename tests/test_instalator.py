"""Instalator na udawanych dyskach, oknach i Jellyfinie: zadne prawdziwe polecenie nie jest wykonywane."""
import copy, http.server, json, os, re, sys, tempfile, threading, unittest, urllib.parse
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'), os.path.join(KORZEN, 'instalator')]
import atrapy
atrapy.wstaw()
sys.dont_write_bytecode = True
import aktualizuj, dysk, instaluj, okna, uslugi
from okna import Blad, Koniec
with mock.patch('threading.Thread.start'):
    from bakaj.integrations import jellyfin as jf
    from bakaj.services import tagi

dysk.wczytaj(os.path.join(KORZEN, 'panel'))
MB, GB = 1 << 20, 10 ** 9
FSTAB = 'PARTUUID=aa-02 / ext4 defaults 0 1\nUUID=staly /mnt/kopie ext4 defaults 0 2\n'


def cz(n, **x):
    return {'name': n, 'path': '/dev/' + n, 'type': 'part', 'size': 100 * GB, 'start': 2048, 'partn': 1, 'mountpoints': [None], 'fstype': None, 'label': None,
            'uuid': None, 'partuuid': None, 'partlabel': None, **x}


def ds(n, *c, **x):
    return {'name': n, 'path': '/dev/' + n, 'type': 'disk', 'size': 1000 * GB, 'serial': 'S-' + n, 'ro': False, 'model': 'Dysk ' + n, 'mountpoints': [None], 'fstype': None,
            'label': None, 'uuid': None, 'partuuid': None, 'partlabel': None, 'children': list(c), **x}


SYSTEM = ds('mmcblk0', cz('mmcblk0p2', fstype='ext4', partuuid='aa-02', mountpoints=['/']))
STALY = ds('sdz', cz('sdz1', fstype='ext4', uuid='staly'))
FILMY = ds('sda', cz('sda1', fstype='ntfs', label='Filmy', uuid='u1'))
PUSTY = ds('sdb')
PENDRIVE = ds('sdc', cz('sdc1', fstype='vfat', mountpoints=['/media/jan/BAKAJ']))


class Cicho(unittest.TestCase):
    def setUp(self):
        self.kat = tempfile.TemporaryDirectory()
        self.addCleanup(self.kat.cleanup)
        for p in (mock.patch.object(okna, 'LOG', os.path.join(self.kat.name, 'log')), mock.patch('builtins.print'), mock.patch('time.sleep')):
            p.start()
            self.addCleanup(p.stop)


class Dyski(Cicho):
    def setUp(self):
        super().setUp()
        f = os.path.join(self.kat.name, 'fstab')
        with open(f, 'w') as p:
            p.write(FSTAB)
        self.dyski, self.zawartosc, self.pytania, self.polecenia = [], None, [], []
        for p in (mock.patch.object(dysk.pomocnik, 'FSTAB', f), mock.patch.object(dysk, 'lista', lambda: copy.deepcopy(self.dyski)),
                  mock.patch.object(dysk, 'podlaczony', lambda: False), mock.patch.object(dysk, 'czytelny', lambda d: ''),
                  mock.patch.object(dysk, 'zajrzyj', lambda p: self.zawartosc), mock.patch.object(dysk, 'info', lambda *a: None),
                  mock.patch.object(dysk, '_znak', lambda: None), mock.patch.object(dysk, 'proba_zapisu', lambda: None)):
            p.start()
            self.addCleanup(p.stop)

    def odp(self, **k):
        for n, l in k.items():
            l = list(l)
            p = mock.patch.object(dysk, n, lambda *a, l=l, n=n: (self.pytania.append((n, a[0])), l.pop(0))[1])
            p.start()
            self.addCleanup(p.stop)

    def test_tylko_bezpieczne_dyski(self):
        self.dyski = [SYSTEM, STALY, FILMY, PUSTY, PENDRIVE]
        l = lambda z: [d['name'] for d in dysk.kandydaci(self.dyski, z)]
        self.assertEqual(l('/media/jan/BAKAJ/bakaj'), ['sda', 'sdb'])
        self.assertEqual(l('/tmp/x'), ['sda', 'sdb', 'sdc'])

    def test_bez_dysku_nie_idzie_dalej(self):
        self.odp(pytanie=[True, True, False])
        self.assertRaises(Koniec, dysk.wybierz, '/tmp')
        self.assertEqual(len(self.pytania), 3)

    def test_dane_wymagaja_wpisania_slowa(self):
        self.dyski, self.zawartosc = [FILMY], (['Wakacje', 'Praca'], 40 * GB, False)
        self.odp(wpisz=['tak', '', 'formatuj'])
        w = dysk.wybierz('/tmp')
        self.assertEqual((w['co'], w['dysk']['path'], len(self.pytania)), ('formatuj', '/dev/sda', 3))
        self.assertIn('Wakacje', self.pytania[0][1])
        self.assertIn('CAŁY', self.pytania[0][1])

    def test_nieczytelna_partycja_to_tez_dane(self):
        self.dyski = [FILMY]
        self.odp(wpisz=['FORMATUJ'])
        self.assertEqual(dysk.wybierz('/tmp')['co'], 'formatuj')

    def test_pusty_dysk_pyta_o_zgode(self):
        self.dyski = [PUSTY]
        self.odp(pytanie=[True])
        self.assertEqual(dysk.wybierz('/tmp')['co'], 'formatuj')

    def test_dysk_bakaj_mozna_zostawic(self):
        self.dyski, self.zawartosc = [ds('sda', cz('sda1', fstype='ext4', uuid='u2'))], (['Filmy'], 40 * GB, True)
        self.odp(wybor=['zostaw'])
        w = dysk.wybierz('/tmp')
        self.assertEqual((w['co'], w['start']), ('zostaw', 2048))
        with mock.patch.object(dysk, 'polecenie', lambda **d: self.polecenia.append(d['op'])), mock.patch.object(dysk, 'sh', lambda *a, **k: ''):
            dysk.przygotuj(w)
        self.assertEqual([p['typ'] for p in self.polecenia], ['podlacz'])

    def test_formatowanie_tylko_raz(self):
        w, stan = {'co': 'formatuj', 'dysk': PUSTY, 'opis': 'x'}, {'padnij': True}

        def polecenie(**d):
            self.polecenia.append(d['op']['typ'])
            if d['op']['typ'] == 'podlacz' and stan['padnij']:
                raise Blad('nie teraz')
        self.dyski = [ds('sdb', cz('sdb1', fstype='ext4', uuid='n'))]
        with mock.patch.object(dysk, 'polecenie', polecenie), mock.patch.object(dysk, 'sh', lambda *a, **k: self.polecenia.append(a)):
            self.assertRaises(Blad, dysk.przygotuj, w)
            stan['padnij'] = False
            dysk.przygotuj(w)
        self.assertEqual(self.polecenia.count('dysk'), 1)
        wzor = next(a for a in self.polecenia if a[0] == 'sed')[2]
        self.assertEqual(wzor, r'\# /mnt/media #s/,x-bakaj\b//')

    def test_zamieniony_dysk_nie_jest_ruszany(self):
        self.dyski = [ds('sdb', serial='INNY')]
        with mock.patch.object(dysk, 'polecenie', lambda **d: self.polecenia.append(d)):
            self.assertRaises(Blad, dysk.przygotuj, {'co': 'zostaw', 'dysk': PUSTY, 'start': 2048, 'opis': 'x'})
        self.assertEqual(self.polecenia, [])


class Foldery(Cicho):
    def test_plan_przechodzi_kontrole_panelu(self):
        with mock.patch.object(tagi, 'DYSK', os.path.realpath(self.kat.name)):
            for l, cele in ((uslugi.plan(False), ['Filmy', 'Seriale']),
                            (uslugi.plan(True), ['Dorosli/Filmy', 'Dorosli/Seriale', 'Dzieci/Filmy', 'Dzieci/Seriale'])):
                w = tagi.sprawdz([{'tag': x['tag'], 'cel': x['cel'], 'nazwy': True, 'hotfolder': True} for x in l])
                self.assertEqual([w[x['tag']]['cel'] for x in l], cele)
        self.assertEqual([x['dziecko'] for x in uslugi.plan(True)], [False, False, True, True])

    def test_nazwy_grup(self):
        for t, w in (('Dorośli', 'Dorosli'), (' Łukasz ', 'Lukasz'), ('a/b', None), ('..', None), ('', None), ('pobrane', None), ('a,b', None), ('x' * 21, None)):
            self.assertEqual(uslugi.nazwa_grupy(t), w, t)

    def test_haslo_tymczasowe(self):
        self.assertEqual(uslugi.tymczasowe('x\nA temporary password is provided for this session: AbC\n...\nA temporary password is provided for this session: dEf9\n'), 'dEf9')
        self.assertIsNone(uslugi.tymczasowe('nic'))


class Qbittorrent(Cicho):
    def uruchom(self, dobre):
        proby, ust = [], []

        class QBit:
            def __init__(s, l, h):
                proby.append((l, h))
                if (l, h) not in dobre:
                    raise Exception('Zły login lub hasło qBittorrenta.')

            def __call__(s, sciezka, dane):
                ust.append(json.loads(dane['json']))
                dobre.append((ust[-1]['web_ui_username'], ust[-1]['web_ui_password']))
        with mock.patch.object(uslugi, 'moduly', lambda p: (None, mock.Mock(QBit=QBit), None)):
            try:
                uslugi.qbittorrent('p', lambda *a, **k: 'temporary password is provided for this session: TMP', 'jan', 'tajne-haslo')
            finally:
                self.proby, self.ust = proby, ust

    def test_nowy(self):
        self.uruchom([('admin', 'TMP')])
        self.assertEqual(self.ust[0]['autorun_program'], '/config/kopiuj.sh "%G" "%F"')

    def test_ponownie(self):
        self.uruchom([('jan', 'tajne-haslo')])

    def test_obce_haslo_nie_blokuje_konta(self):
        self.assertRaises(Blad, self.uruchom, [])
        self.assertLess(len(self.proby), 5)


class Jellyfin(Cicho):
    """Udawany serwer pilnuje kolejnosci kreatora i uprawnien tak jak wersja 12.4."""
    def setUp(self):
        super().setUp()
        t = self
        t.s = {'gotowy': False, 'konta': {}, 'bib': [], 'start': 2, 'tokeny': {}, 'zle': []}

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def odp(self, kod, d=None):
                b = b'' if d is None else json.dumps(d).encode()
                self.send_response(kod)
                self.send_header('Content-Length', str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def rob(self):
                s, u = t.s, urllib.parse.urlsplit(self.path)
                q, p = dict(urllib.parse.parse_qsl(u.query)), u.path
                n = int(self.headers.get('Content-Length') or 0)
                d = json.loads(self.rfile.read(n)) if n else {}
                if s['start']:
                    s['start'] -= p != '/System/Info/Public'
                    return self.odp(200 if p == '/System/Info/Public' else 503, {})
                if p == '/Branding/Configuration':
                    return self.odp(200, {})
                if p == '/System/Info/Public':
                    return self.odp(200, {'StartupWizardCompleted': s['gotowy']})
                if p.startswith('/Startup/'):
                    if s['gotowy']:
                        return self.odp(401)
                    if p == '/Startup/User' and self.command == 'GET':
                        s['konta'].setdefault('root', {'haslo': ''})
                        return self.odp(200, {})
                    if p == '/Startup/User':
                        if 'root' not in s['konta']:
                            return self.odp(404)
                        del s['konta']['root']
                        s['konta'][d['Name']] = {'haslo': d['Password'], 'Policy': {'IsAdministrator': True, 'EnableAllFolders': True}}
                    s['gotowy'] = s['gotowy'] or p == '/Startup/Complete'
                    return self.odp(204)
                if p == '/Users/AuthenticateByName':
                    k = s['konta'].get(d['Username'])
                    if not k or k['haslo'] != d['Pw']:
                        return self.odp(401)
                    s['tokeny']['tok'] = d['Username']
                    return self.odp(200, {'AccessToken': 'tok', 'User': {'Id': 'id-' + d['Username'], 'Name': d['Username']}})
                if s['tokeny'].get((re.search('Token="(.*?)"', self.headers['Authorization']) or [0, ''])[1]) is None:
                    return self.odp(401)
                konto = lambda n: {'Id': 'id-' + n, 'Name': n, 'Policy': s['konta'][n]['Policy']}
                if p == '/Library/VirtualFolders' and self.command == 'GET':
                    return self.odp(200, s['bib'])
                if p == '/Library/VirtualFolders':
                    s['bib'].append({'Name': q['name'], 'Locations': [q['paths']], 'CollectionType': q['collectionType'], 'ItemId': 'bib%d' % len(s['bib'])})
                    return self.odp(204)
                if p == '/Users':
                    return self.odp(200, [konto(n) for n in s['konta']])
                if p == '/Users/New':
                    s['konta'][d['Name']] = {'haslo': d.get('Password', ''), 'Policy': {'IsAdministrator': False, 'EnableAllFolders': True, 'AuthenticationProviderId': 'x'}}
                    return self.odp(200, konto(d['Name']))
                if p.endswith('/Policy'):
                    if not d.get('AuthenticationProviderId'):
                        return self.odp(400)
                    s['konta'][p.split('/')[2][3:]]['Policy'] = d
                    return self.odp(204)
                if p == '/Library/Refresh':
                    return self.odp(204)
                s['zle'].append(p)
                self.odp(404)
            do_GET = do_POST = rob
        srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        t.addCleanup(srv.server_close)
        t.addCleanup(srv.shutdown)
        prawdziwe = http.client.HTTPConnection
        for p in (mock.patch.object(http.client, 'HTTPConnection', lambda h, port, **k: prawdziwe(h, srv.server_port, **k)),
                  mock.patch.object(jf, 'PLIK', os.path.join(self.kat.name, 'jellyfin.token'))):
            p.start()
            t.addCleanup(p.stop)

    def ustaw(self, haslo='haslo-rodzica'):
        uslugi.jellyfin(os.path.join(KORZEN, 'panel'), 'Rodzic', haslo, uslugi.plan(True), '')

    def test_od_zera_i_drugi_raz(self):
        self.ustaw()
        dziecko = self.s['konta']['Dziecko']['Policy']
        self.assertEqual((dziecko['EnableAllFolders'], dziecko['IsAdministrator'], dziecko['EnabledFolders']), (False, False, ['bib2', 'bib3']))
        self.assertEqual([b['Locations'][0] for b in self.s['bib']], ['/media/Dorosli/Filmy', '/media/Dorosli/Seriale', '/media/Dzieci/Filmy', '/media/Dzieci/Seriale'])
        self.assertEqual((jf.zapisane()['token'], jf.zapisane()['uzytkownik'], self.s['zle']), ('tok', 'id-Rodzic', []))
        self.ustaw()
        self.assertEqual((len(self.s['bib']), sorted(self.s['konta'])), (4, ['Dziecko', 'Rodzic']))

    def test_przerwane_przed_ograniczeniem_konta(self):
        self.ustaw()
        self.s['konta']['Dziecko']['Policy']['EnableAllFolders'] = True
        self.ustaw()
        self.assertIs(self.s['konta']['Dziecko']['Policy']['EnableAllFolders'], False)

    def test_zle_haslo(self):
        self.ustaw()
        with self.assertRaisesRegex(Blad, 'obecne hasło'):
            self.ustaw('inne-haslo')


class Przebieg(Cicho):
    def test_pliki_programu(self):
        p = os.path.join(self.kat.name, 'p')
        with mock.patch.object(instaluj, 'PANEL', p), mock.patch.object(instaluj, 'JA', 'jan'):
            instaluj.program()
        self.assertEqual(aktualizuj.wszystkie(p), aktualizuj.wszystkie(os.path.join(KORZEN, 'panel')))
        for n in aktualizuj.ADMIN:
            with open(os.path.join(p, n), 'rb') as f:
                self.assertNotIn(b'hartall', f.read(), n)
        with open(os.path.join(p, 'akt-root.py'), encoding='utf-8') as f:
            self.assertIn("FOLDER = '/home/jan/media-server'", f.read())

    def test_powtorz_i_pomin(self):
        ile, odp = {'a': 0, 'b': 0}, ['znowu', 'pomin']

        def a(o):
            ile['a'] += 1
            if ile['a'] == 1:
                raise ValueError('x')

        def b(o):
            ile['b'] += 1
            raise Blad('y')
        with mock.patch.object(instaluj, 'wybor', lambda *x: odp.pop(0)):
            self.assertEqual(instaluj.wykonaj([('A', a, False, 1), ('B', b, True, 1)], {}), ['B'])
        self.assertEqual(ile, {'a': 2, 'b': 1})
        with mock.patch.object(instaluj, 'wybor', lambda t, o: self.assertEqual(len(o), 1)):  # tego kroku nie mozna pominac
            self.assertRaises(Koniec, instaluj.wykonaj, [('B', b, False, 1)], {})

    def test_cudza_instalacja_zostaje(self):
        b = os.path.join(self.kat.name, 'media-server')
        os.makedirs(b)
        with mock.patch.object(instaluj, 'BAZA', b), mock.patch.object(instaluj, 'ZNACZNIK', b + '/x'), mock.patch.object(instaluj, 'sprawdz_system'), \
                mock.patch.object(instaluj, 'uprawnienia'), mock.patch('shutil.which', lambda n: n), self.assertRaisesRegex(Blad, 'już istnieje'):
            instaluj.main()

    def test_hasla_nie_trafiaja_do_dziennika(self):
        proces = mock.MagicMock(stdout=['BardzoTajne1 nie\n'][:0])
        proces.__enter__.return_value = proces
        proces.wait.return_value = 0
        with mock.patch('subprocess.Popen', return_value=proces) as r, mock.patch.object(instaluj, 'czytaj', lambda *a: 'include = /etc/samba/panel.conf'):
            instaluj.k_samba({'haslo': 'BardzoTajne1'})
        self.assertIn('BardzoTajne1', str(proces.stdin.write.call_args_list))
        self.assertNotIn('BardzoTajne1', str(r.call_args_list))
        with open(okna.LOG, encoding='utf-8') as f:
            self.assertNotIn('BardzoTajne1', f.read())


class Postep(Cicho):
    def test_apt_i_obrazy(self):
        self.assertEqual(okna.postep_apt('dlstatus:2:50.0:Retrieving file 2 of 4\n'), (.2, 'pobieranie 50%'))
        u, s = okna.postep_apt('pmstatus:libc6:arm64:50.0000:Unpacking libc6:arm64 (arm64)\n')
        self.assertEqual((round(u, 2), s), (.7, 'libc6:arm64'))
        self.assertIsNone(okna.postep_apt('Get:1 http://deb.debian.org trixie InRelease'))
        p = okna.PostepObrazow()
        self.assertIsNone(p(' Image jellyfin/jellyfin:latest Pulling '))
        p(' 0123456789ab Pulling fs layer ')
        self.assertEqual(p(' ba9876543210 Already exists ')[0], .5)
        self.assertEqual(p(' 0123456789ab Pull complete '), (1, 'części 2 z 2'))

    def test_pasek_rosnie_i_miesci_sie_w_wierszu(self):
        p = okna.Pasek()
        with mock.patch('threading.Thread.start'):
            p.krok(20, 60, 'Krok')
        p.praca('Instaluję programy', 0, .5)
        p.ile(1, 'x' * 200)
        self.assertIn(' 40%', p.wiersz(80))
        self.assertLess(len(p.wiersz(80)), 80)
        p.ile(.1)
        self.assertIn(' 40%', p.wiersz(80))  # nie cofa sie
        p.praca('Dalej', .5, 1)
        p.ile(1)
        self.assertIn(' 60%', p.wiersz(80))

    def test_wagi_krokow(self):
        self.assertEqual(sum(k[3] for k in instaluj.KROKI), 100)


if __name__ == '__main__':
    unittest.main()
