"""Przygotowanie dysku i praca z kilkoma dyskami, na folderach tymczasowych i udawanym Jellyfinie."""
import collections, json, os, sys, tempfile, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
from bakaj.core.bledy import Blad
with mock.patch('threading.Thread.start'):
    import biblioteka, codziennie, dyski, historia
    from bakaj.integrations import jellyfin as jf
    from bakaj.services import dostep, kopiowanie, praca, przygotowanie as P, tagi

GB = 10 ** 9


class Jellyfin:
    """Tyle z API Jellyfina, ile uzywa przygotowanie. widoczne: foldery, ktore widzi kontener."""
    def __init__(self, mnt):
        self.mnt, self.bib, self.dyski, self.zapisy = mnt, [], True, []
        self.konta = {'r1': {'Id': 'r1', 'Name': 'Rodzic', 'Policy': {'IsAdministrator': True, 'EnableAllFolders': True}},
                      'd1': {'Id': 'd1', 'Name': 'Dziecko', 'Policy': {'EnableAllFolders': False, 'EnabledFolders': [], 'MaxParentalRating': 7}}}
        self.podglad = []  # co widzialo dziecko po kazdej zmianie

    def dodaj(self, nazwa, typ, *foldery):
        self.bib.append({'Name': nazwa, 'CollectionType': typ, 'Locations': list(foldery), 'ItemId': 'b-%d' % len(self.bib)})
        return self.bib[-1]

    def widzi(self, kto):
        p = self.konta[kto]['Policy']
        return {b['Name'] for b in self.bib if p.get('EnableAllFolders') or b['ItemId'].replace('-', '') in [i.replace('-', '') for i in p.get('EnabledFolders') or []]}

    def __call__(self, metoda, sciezka, dane=None, timeout=20, **q):
        w = self.odp(metoda, sciezka, dane, q)
        if metoda == 'POST' and 'Validate' not in sciezka:
            self.zapisy.append(sciezka)
            self.podglad.append(self.widzi('d1'))
        return w

    def odp(self, metoda, sciezka, dane, q):
        if sciezka == '/Users':
            return json.loads(json.dumps(list(self.konta.values())))
        if sciezka == '/Library/VirtualFolders' and metoda == 'GET':
            return json.loads(json.dumps(self.bib))
        if sciezka == '/Library/VirtualFolders':
            assert not any(b['Name'] == q['name'] for b in self.bib)
            self.dodaj(q['name'], q['collectionType'], q['paths'])
        elif sciezka.endswith('/Paths'):
            next(b for b in self.bib if b['Name'] == dane['Name'])['Locations'].append(dane['PathInfo']['Path'])
        elif sciezka.endswith('/Policy'):
            self.konta[sciezka.split('/')[2]]['Policy'] = dane
        elif 'ValidatePath' in sciezka and dane['Path'].startswith('/dyski') and not self.dyski:
            raise jf.Brak('404')
        return {}


class QBit:
    def __init__(self):
        self.restarty = 0

    def __call__(self, *a):
        return ''

    def restart(self):
        self.restarty += 1


class Baza(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.mnt = os.path.realpath(t.name)
        self.d1, self.d2, self.panel = (os.path.join(self.mnt, n) for n in ('media', 'filmy2', 'panel'))
        for p in (self.d1 + '/pobrane', self.d2, self.panel + '/kolejka', self.panel + '/torrenty', self.panel + '/qBittorrent'):
            os.makedirs(p)
        self.podlaczone = [self.d1, self.d2]
        plik = lambda n: os.path.join(self.panel, n)
        with open(plik('tagi.json'), 'w') as f:
            f.write('{}')
        self.jf, self.qb, self.staly = Jellyfin(self.mnt), QBit(), True
        lista = lambda: [{'rodzaj': 'USB', 'ochrona': 'biblioteka', 'model': 'WDC', 'rozmiar': GB, 'czesci': [
            {'wolne': False, 'rozruch': False, 'fs': 'ext4', 'punkt': p, 'etykieta': os.path.basename(p), 'rozmiar': GB, 'staly': self.staly}]} for p in self.podlaczone]
        for o, n, w in ((codziennie, 'DYSK', self.d1), (codziennie, 'MNT', self.mnt), (codziennie, 'TAGI', plik('tagi.json')), (codziennie, 'STAN', plik('codziennie.json')), (codziennie, 'LOG', plik('c.log')),
                        (codziennie, 'dysk_jest', lambda: self.d1 in self.podlaczone), (codziennie.os.path, 'ismount', lambda p: p in self.podlaczone),
                        (tagi, 'TAGI', plik('tagi.json')), (tagi, 'WATCHED', plik('qBittorrent/w.json')), (tagi, 'TORRENTY', plik('torrenty')), (kopiowanie, 'DYSK', self.d1),
                        (kopiowanie, 'KOLEJKA', plik('kolejka')), (kopiowanie, 'KLOG', plik('k.log')), (kopiowanie.historia, 'dopisz', lambda *a: None), (P, 'DANE', self.panel), (P, 'ROLE', plik('role.json')),
                        (dyski, 'lista', lista), (jf, 'api', self.jf), (P.time, 'sleep', lambda s: None)):
            p = mock.patch.object(o, n, w)
            p.start()
            self.addCleanup(p.stop)

    def stan(self, punkt=None):
        return next(d for d in P.stan()['dyski'] if d['punkt'] == (punkt or self.d2))

    def przygotuj(self, punkt=None, **d):
        class Od_razu:
            def __init__(s, target, args, daemon):
                s.start = lambda: target(*args)
        with mock.patch.object(P.threading, 'Thread', Od_razu):
            return P.przygotuj(self.qb, {'dysk': punkt or self.d2, **d})


class Przygotowanie(Baza):
    def test_czysty_dysk(self):
        self.assertEqual((self.stan()['stan'], self.stan()['numer']), ('nowy', 2))
        self.assertEqual(os.listdir(self.d2), [])  # samo sprawdzenie niczego nie tworzy
        w = self.przygotuj()
        self.assertEqual((w['blad'], w['gotowe'], [k['stan'] for k in w['kroki']]), ('', True, ['ok'] * 4))
        self.assertEqual(sorted(os.listdir(self.d2)), ['dysk2_dziecko', 'dysk2_rodzic', 'dysk2_wspolne'])
        t = tagi.tagi()
        self.assertEqual(t['dysk2-dziecko-seriale'], {'cel': 'dysk2_dziecko/seriale', 'nazwy': False, 'hotfolder': True})
        self.assertEqual((len(t), t['dysk2-rodzic-filmy']['nazwy'], self.qb.restarty), (6, True, 1))
        self.assertEqual(self.stan()['stan'], 'gotowy')
        self.assertEqual(self.jf.widzi('d1'), {'Filmy', 'Seriale', 'Filmy (Dziecko)', 'Seriale (Dziecko)'})
        self.assertEqual(self.jf.konta['d1']['Policy']['MaxParentalRating'], 7)
        self.assertIn('/dyski/filmy2/dysk2_rodzic/filmy', next(b for b in self.jf.bib if b['Name'] == 'Filmy (Rodzic)')['Locations'])
        self.assertEqual({b['folder'] for b in dostep.stan()['biblioteki']}, {x['cel'] for x in P.plan(2)})

    def test_drugi_raz_nic_nie_zmienia(self):
        self.przygotuj()
        ile = len(self.jf.zapisy)
        self.assertTrue(self.przygotuj()['gotowe'])
        self.assertEqual((self.jf.zapisy[ile:], self.qb.restarty), (['/Library/Refresh'], 1))

    def test_dwa_dyski_w_tych_samych_bibliotekach(self):
        self.przygotuj(self.d1)
        self.przygotuj()
        self.assertEqual((self.stan(self.d1)['numer'], self.stan(self.d1)['stan'], self.stan()['stan'], len(self.jf.bib)), (1, 'gotowy', 'gotowy', 6))
        self.assertTrue(all(len(b['Locations']) == 2 for b in self.jf.bib))

    def test_dziecko_nigdy_nie_widzi_rodzica(self):
        for wszystko in (True, False):
            self.jf.bib, self.jf.podglad = [], []
            stara = self.jf.dodaj('Stare', 'movies', '/media/Stare')
            self.jf.konta['d1']['Policy'] = {'EnableAllFolders': wszystko, 'EnabledFolders': [stara['ItemId']]}
            self.assertEqual(self.przygotuj()['blad'], '')
            self.assertFalse([w for w in self.jf.podglad if any('Rodzic' in n for n in w)])
            self.assertIn('Stare', self.jf.widzi('d1'))

    def test_obca_biblioteka_filmy(self):
        """Biblioteka „Filmy”, ktorej dziecko nie widzi, moze miec filmy dla doroslych: nie wolno jej pokazac."""
        obca = self.jf.dodaj('Filmy', 'movies', '/media/Dorosli')
        self.przygotuj()
        self.assertEqual(obca['Locations'], ['/media/Dorosli'])
        self.assertNotIn('Filmy', self.jf.widzi('d1'))
        self.assertIn('Filmy (Wspólne)', self.jf.widzi('d1'))

    def test_widziana_biblioteka_filmy_jest_wspolna(self):
        b = self.jf.dodaj('Filmy', 'movies', '/media/Jellyfin/Filmy')
        self.jf.konta['d1']['Policy']['EnabledFolders'] = [b['ItemId']]
        self.przygotuj()
        self.assertEqual(b['Locations'], ['/media/Jellyfin/Filmy', '/dyski/filmy2/dysk2_wspolne/filmy'])

    def test_role(self):
        self.jf.konta['x2'] = {'Id': 'x2', 'Name': 'Babcia', 'Policy': {'EnableAllFolders': False}}
        self.assertRaises(Blad, self.przygotuj, role={'r1': 'dziecko'})
        self.assertRaises(Blad, self.przygotuj, role={'obcy': 'rodzic'})
        self.assertRaises(Blad, self.przygotuj, role={'x2': 'rodzic'})  # bez potwierdzenia
        self.przygotuj(role={'x2': 'rodzic'}, zgoda=['x2'])
        self.przygotuj(role={'x2': 'rodzic'})  # juz potwierdzone
        self.assertEqual((len(self.jf.widzi('x2')), len(self.jf.widzi('d1'))), (6, 4))

    def test_konto_dziecka_nigdy_nie_dostanie_filmow_rodzica(self):
        """Ani wybor w oknie, ani zgoda, ani rola zapisana wczesniej przez pomylke nie otwieraja dziecku folderow rodzica."""
        dziecko = {'Filmy', 'Seriale', 'Filmy (Dziecko)', 'Seriale (Dziecko)'}
        for d in ({'role': {'d1': 'rodzic'}}, {'role': {'d1': 'rodzic'}, 'zgoda': ['d1']}):
            self.assertRaises(Blad, self.przygotuj, **d)
        self.assertEqual((self.jf.bib, os.listdir(self.d2)), ([], []))
        os.makedirs(P.DANE, exist_ok=True)
        P.jsony.zapisz(P.ROLE, {'d1': 'rodzic'})
        self.przygotuj()
        self.assertEqual((self.jf.widzi('d1'), {k['login']: k['rola'] for k in P.stan()['konta']}), (dziecko, {'Rodzic': 'rodzic', 'Dziecko': 'dziecko'}))
        self.assertFalse([w for w in self.jf.podglad if any('Rodzic' in n for n in w)])
        self.jf.konta['d1']['Policy']['EnableAllFolders'] = True  # ktos zmienil to w samym Jellyfinie
        self.assertEqual(self.stan()['stan'], 'braki')
        self.przygotuj()
        self.assertEqual((self.jf.widzi('d1'), self.stan()['stan']), (dziecko, 'gotowy'))

    def test_nazwy_kont_dzieci(self):
        for n, w in (('Dziecko', True), ('dzieci', True), ('Konto dziecka', True), ('Kids', True), ('Child 2', True), ('Babcia', False), ('Rodzic', False), ('Kidman', False)):
            self.assertEqual(bool(P.DZIECIECE.search(n)), w, n)

    def test_jellyfin_nie_widzi_dysku(self):
        self.jf.dyski = False
        w = self.przygotuj()
        self.assertEqual((w['gotowe'], w['blad'], [k['stan'] for k in w['kroki']]), (False, '', ['ok', 'ok', 'pominiety', 'pominiety']))
        self.assertIn('jellyfin-dyski.sh', P.stan()['polecenie'])
        self.assertEqual((self.stan()['stan'], self.jf.bib), ('braki', []))
        self.jf.dyski = True
        self.assertTrue(self.przygotuj()['gotowe'])
        self.assertEqual(P.stan()['polecenie'], '')

    def test_istniejace_pliki_zostaja(self):
        os.makedirs(self.d2 + '/dysk2_rodzic/filmy/Film (2001)')
        open(self.d2 + '/inne.txt', 'w').close()
        self.assertEqual(self.stan()['stan'], 'braki')
        self.przygotuj()
        self.assertTrue(os.path.isdir(self.d2 + '/dysk2_rodzic/filmy/Film (2001)') and os.path.exists(self.d2 + '/inne.txt'))

    def test_odmowy(self):
        open(self.d2 + '/dysk2_rodzic', 'w').close()
        self.assertIn('nie jest zwykły folder', self.przygotuj()['blad'])
        os.remove(self.d2 + '/dysk2_rodzic')
        self.staly = False
        self.assertRaises(Blad, self.przygotuj)
        self.staly = True
        self.assertRaises(Blad, self.przygotuj, '/')
        self.podlaczone = [self.d2]
        self.assertRaises(Blad, self.przygotuj)

    def test_numery(self):
        self.przygotuj()
        d3 = os.path.join(self.mnt, 'nowy')
        os.mkdir(d3)
        self.podlaczone = [self.d1, d3]  # dysk 2 jest odpiety, ale jego numer jest dalej zajety przez tagi
        self.assertEqual(self.stan(d3)['numer'], 3)
        os.mkdir(d3 + '/dysk2_rodzic')
        self.podlaczone.append(self.d2)
        self.assertEqual([self.stan(self.d2)['stan'], self.stan(d3)['stan']], ['gotowy', 'konflikt'])


class KilkaDyskow(Baza):
    def setUp(self):
        super().setUp()
        self.przygotuj()

    def zadanie(self, tag, plik='Film.2001'):
        with open(os.path.join(self.d1, 'pobrane', plik), 'wb') as f:
            f.write(b'x' * 100)
        with open(os.path.join(self.panel, 'kolejka', '1'), 'w') as f:
            f.write(tag + '\0/downloads/' + plik)

    def log(self):
        with open(kopiowanie.KLOG, encoding='utf-8') as f:
            return f.read()

    def test_kopiowanie_na_drugi_dysk(self):
        self.zadanie('dysk2-wspolne-seriale')
        kopiowanie.obsluz_kolejke()
        self.assertEqual(os.listdir(self.d2 + '/dysk2_wspolne/seriale'), ['Film.2001'])
        self.assertEqual(kopiowanie.zadania(), [])

    def test_odpiety_dysk_czeka(self):
        self.zadanie('dysk2-wspolne-seriale')
        self.podlaczone = [self.d1]
        for _ in range(3):
            kopiowanie.obsluz_kolejke()
        self.assertEqual((kopiowanie.zadania(), kopiowanie.do_zrobienia(), self.log().count('CZEKA')), (['1'], [], 1))
        self.assertEqual(os.listdir(self.d1), ['pobrane'])  # nic nie trafilo na inny dysk
        self.assertFalse(codziennie.pelna('dysk2_rodzic/filmy').startswith(self.d1))
        tagi.zapisz_tagi(self.qb, [dict(t, tag=n) for n, t in tagi.tagi().items()])  # zapis innych tagow dalej dziala
        self.assertEqual(os.listdir(self.d1), ['pobrane'])
        self.podlaczone = [self.d1, self.d2]
        kopiowanie.obsluz_kolejke()
        self.assertEqual(kopiowanie.zadania(), [])

    def test_brak_miejsca(self):
        self.zadanie('dysk2-wspolne-seriale')
        with mock.patch.object(kopiowanie.shutil, 'disk_usage', lambda p: collections.namedtuple('U', 'free')(1000)):
            kopiowanie.obsluz_kolejke()
        self.assertIn('za mało miejsca', self.log())
        self.assertEqual(os.listdir(self.d2 + '/dysk2_wspolne/seriale'), [])

    def test_sciezki_w_obie_strony(self):
        for rel in ('dysk2_rodzic/filmy', 'Jellyfin/Filmy'):
            p = os.path.join(codziennie.korzen(rel), *rel.split('/'))
            self.assertEqual(codziennie.wzgledna(p).replace(os.sep, '/'), rel)
            self.assertEqual(os.path.normpath(codziennie.z_jellyfina(codziennie.do_jellyfina(p))), p)
        self.assertEqual(codziennie.do_jellyfina(self.d1 + os.sep + 'a'), '/media/a')

    def test_te_same_numery_plikow_na_dwoch_dyskach(self):
        """Dwa dyski moga miec plik o tym samym numerze i-wezla; usuniecie jednego filmu nie moze trafic w drugi."""
        st = collections.namedtuple('St', 'st_ino')(77)
        a, b = codziennie.nr(os.path.join(self.d1, 'Filmy', 'a'), st), codziennie.nr(os.path.join(self.d2, 'dysk2_rodzic', 'filmy', 'b'), st)
        self.assertEqual((a, b), ('77', '77-d2'))

    def test_skan_i_usuniecie_filmu(self):
        for d, rel in ((self.d1, 'Filmy'), (self.d2, 'dysk2_wspolne/filmy')):
            os.makedirs(os.path.join(d, rel, 'Film (2001)'))
            with open(os.path.join(d, rel, 'Film (2001)', 'film.mkv'), 'wb') as f:
                f.write(b'x' * 10)
        with open(codziennie.TAGI) as f:
            t = json.load(f)
        t['Filmy'] = {'cel': 'Filmy', 'nazwy': True, 'hotfolder': False}
        with open(codziennie.TAGI, 'w') as f:
            json.dump(t, f)
        with mock.patch.object(biblioteka, 'PLIK', os.path.join(self.panel, 'b.json')), mock.patch.object(biblioteka, 'BAZA', os.path.join(self.panel, 'brak.db')), mock.patch.object(biblioteka, 'zbadaj', lambda x: None):
            s = biblioteka.skan()
            self.assertEqual(({f['folder'] for f in s['filmy']}, len(s['duplikaty'])), ({'Filmy', 'dysk2_wspolne/filmy'}, 1))
            f = next(f for f in s['filmy'] if f['folder'].startswith('dysk2'))
            d = {k: f[k] for k in ('nr', 'folder', 'nazwa')}
            w = biblioteka.usun_film(d)
            biblioteka.usun_film({**d, 'token': w['token']})
        self.assertEqual((os.listdir(self.d2 + '/dysk2_wspolne/filmy'), os.listdir(self.d1 + '/Filmy')), ([], ['Film (2001)']))

    def test_nazwy_odpietego_dysku_sa_pamietane(self):
        with open(codziennie.STAN, 'w') as f:
            json.dump({'_foldery': ['dysk2_rodzic/filmy'], '5-d2': 'reczne', '6': 'gotowe'}, f)
        self.podlaczone = [self.d1]
        codziennie.przebieg()
        with open(codziennie.STAN) as f:
            s = json.load(f)
        self.assertEqual((s.get('5-d2'), '6' in s, s['_foldery']), ('reczne', False, ['dysk2_rodzic/filmy']))


if __name__ == '__main__':
    unittest.main()
