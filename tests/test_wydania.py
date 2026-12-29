"""Aktualizacje z GitHuba na udawanych odpowiedziach: testy nie lacza sie z internetem."""
import hashlib, io, json, os, sys, tempfile, unittest, urllib.error
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
from bakaj.core.bledy import Blad
from bakaj.services import wydania

PACZKA = b'paczka'
PRAWDZIWE = wydania.otworz


def wydanie(tag='v2.0.0', nazwa='bakaj-2.0.0.tar.gz', adres='https://github.com/hartall/bakaj/releases/download/v2.0.0/bakaj-2.0.0.tar.gz', skrot=None):
    return {'tag_name': tag, 'body': '- Zmiana', 'published_at': '2027-01-02T03:04:05Z',
            'assets': [{'name': nazwa, 'size': 6, 'browser_download_url': adres, 'digest': skrot if skrot is not None else 'sha256:' + hashlib.sha256(PACZKA).hexdigest()}]}


class Wydania(unittest.TestCase):
    def setUp(self):
        self.odp, self.adresy = wydanie(), []
        for m in (mock.patch.object(wydania, 'PLIK', os.path.join(tempfile.mkdtemp(), 'g.json')), mock.patch.object(wydania, 'otworz', self.otworz)):
            m.start()
            self.addCleanup(m.stop)

    def otworz(self, url, *a):
        self.adresy.append(url)
        if isinstance(self.odp, Exception):
            raise self.odp
        return json.dumps(self.odp).encode() if 'api.github.com' in url else PACZKA

    def test_sprawdzenie(self):
        self.assertEqual(wydania.stan(), {'repo': 'hartall/bakaj'})
        s = wydania.sprawdz({'repo': ' https://github.com/Ktos/moj.bakaj.git '})
        self.assertEqual((s['repo'], s['wydanie']['wersja'], s['wydanie']['data']), ('Ktos/moj.bakaj', '2.0.0', '2027-01-02'))
        self.assertEqual(self.adresy, ['https://api.github.com/repos/Ktos/moj.bakaj/releases/latest'])

    def test_zla_nazwa_nie_wysyla_zapytania(self):
        for r in ('hartall', 'a/b/c', '../x', 'a b/c', 'https://zly.pl/a/b', 'a/b?x=1'):
            with self.subTest(r=r), self.assertRaisesRegex(Blad, 'KONTO/NAZWA'):
                wydania.sprawdz({'repo': r})
        self.assertEqual(self.adresy, [])

    def test_bledy_githuba(self):
        for kod, tekst in ((404, 'żadnego wydania'), (403, 'przerwę'), (500, 'błędem 500')):
            self.odp = urllib.error.HTTPError('x', kod, 'x', {}, io.BytesIO())
            with self.subTest(kod=kod), self.assertRaisesRegex(Blad, tekst):
                wydania.sprawdz({})
        self.odp = OSError()
        with self.assertRaisesRegex(Blad, 'połączyć'):
            wydania.sprawdz({})
        self.assertEqual(wydania.stan(), {'repo': 'hartall/bakaj'})  # nieudane sprawdzenie niczego nie zapisuje

    def test_pobranie(self):
        self.assertEqual(wydania.pobierz(), ('2.0.0', PACZKA))
        for x in (wydanie(skrot='sha256:' + '0' * 64), wydanie(skrot=''), wydanie(adres='https://zly.pl/bakaj-2.0.0.tar.gz'), wydanie(nazwa='inne.tar.gz'), wydanie(tag='nowa')):
            self.odp = x
            with self.subTest(x=x), self.assertRaises(Blad):
                wydania.pobierz()

    def test_etap_i_ostatni_blad(self):
        self.odp = OSError()
        with self.assertRaises(Blad):
            wydania.sprawdz({})
        self.assertEqual((wydania.teraz['etap'], 'połączyć' in wydania.teraz['blad']['tekst']), ('', True))
        self.odp = wydanie()
        wydania.sprawdz({})
        self.assertEqual(wydania.teraz, {'etap': '', 'blad': None})

    def test_pobieranie_po_kawalku(self):
        ile = []
        with mock.patch.object(wydania.urllib.request, 'build_opener') as b:
            b.return_value.open.side_effect = lambda *a, **k: io.BytesIO(b'x' * 150_000)
            self.assertEqual(len(PRAWDZIWE('https://x', 200_000, 5, 'x', ile.append)), 150_000)
            self.assertEqual(ile, [0, 65536, 131072, 150000])
            with self.assertRaisesRegex(Blad, 'za duża'):
                PRAWDZIWE('https://x', 100_000, 5, 'x')

    def test_opis_wydania(self):
        import wydanie as narzedzie
        with open(os.path.join(KORZEN, 'panel', 'panel.html'), encoding='utf-8') as f:
            wersja, opis = narzedzie.opis(f.read())
        pl, en = opis.split('## English')
        self.assertRegex(wersja, r'^\d+\.\d+\.\d+$')
        self.assertEqual(pl.count('\n- ') + 1, en.count('\n- '))
        self.assertNotRegex(en, '[ąćęłńóśźż]')


if __name__ == '__main__':
    unittest.main()
