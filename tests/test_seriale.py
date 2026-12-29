"""Szukaj seriali: sezon i odcinki z prawdziwych nazw, odrzucanie innych tytulow i ukladanie wynikow. Nic nie laczy sie z internetem."""
import os, sys, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
from bakaj.core.bledy import Blad
from bakaj.core.odcinki import rozpoznaj
with mock.patch('threading.Thread.start'):
    from bakaj.services import seriale

NAZWY = {
    'Pionek [S01E03] [1080p] [SKTS]': ([1], [3]), 'Pionek [2026]  [S01E01-E02] [1080p]': ([1], [1, 2]), 'Pionek (2026) (S01E01-02) [1080p]': ([1], [1, 2]),
    'Pionek [Sezon01] [2160p] [SKST]': ([1], []), 'Pionek *2026* Sezon 1 [S01] [1080p.WEB-DL.H.264.DDP5.1]': ([1], []), 'Pionek (2026) [S01.720p.WEB-DL.MPEG.AAC]': ([1], []),
    'The Office PL (2026) [Sezon 6] [E01-E03] [AVC]': ([6], [1, 2, 3]), 'Biuro - The Office US *2005-2013* [S01-S09]': (list(range(1, 10)), []),
    'M jak Miłość (2025) [E1897-1898][x-264][PL]': ([], [1897, 1898]), 'M jak miłość E1851-1952 PL AL3X': ([], [1851, 1852]), 'M jak miłość [odc.1784-1785]': ([], [1784, 1785]),
    'Wednesday (2025) (Sezon 2 Odcinek 1 – 4 ) MULTi': ([2], [1, 2, 3, 4]), 'Platoniczna przyjaźń / Platonic [Sezon 2] [3-4-9 Odcinek]': ([2], [3, 4, 9]),
    'Świat według Kiepskich [Sezony 01-35] [Odcinki 1-558]': (list(range(1, 36)), []), 'Teściowie (3 Sezony) PL AL3X': ([1, 2, 3], []), 'Zaraz wracam S01E44-45 (Finał sezonu) PL': ([1], [44, 45]),
    'Świat według Kiepskich S 05- 13 (2003-2007) [480p]': (list(range(5, 14)), []), 'Świat według Kiepskich *ROK NN* [SNN 2] [E01-12] [WEB-DL]': ([2], list(range(1, 13))), "Ocean's 11 - 12": ([], []),
    'Breaking.Bad.S01E05-720p.WEB': ([1], [5]), 'Show S01E01-1080p': ([1], [1]), 'Show S02E01E02E03 720p': ([2], [1, 2, 3]), 'Show S01E01-S01E08': ([1], list(range(1, 9))), 'Show S01E01-S03E10': ([1, 2, 3], []),
    'Show 1x05 720p x264': ([1], [5]), 'Chirurdzy-Greys Anatomy S020E02 1080p': ([20], [2]), 'The Hunting Party (2025–2026) [Sezony 1–2] [23 odcinki]': ([1, 2], []),
    'One Piece [2024-2025] (Season 21 - Egghead 1089-1154) 1080p': ([21], []), 'Show Sezon 2 - 10 bit': ([2], []), 'Film (2006) [480p] [BDRip] 1920x1080 x264': ([], [])}


def opis(ident, znane, kraje=('PL',), lata=(2025, 2027), sezony=((1, 6),)):
    return {'id': ident, 'tytul': znane[0], 'pytania': [znane[0]], 'znane': {seriale.nazwij.norm(z) for z in znane}, 'w_tytulach': set(), 'kraje': set(kraje), 'lata': lata, 'rok': lata[0] + 1,
            'sezony': [{'nr': n, 'nazwa': '', 'ile': i, 'data': '2026-09-10'} for n, i in sezony]}


PIONEK = opis(-304490, ['Pionek'])
LISTA = ['Pionek *2026* Sezon 1 [S01] [1080p.WEB-DL.H.264.DDP5.1] [PL]', 'Pionek [Sezon01] [2160p]', 'Pionek [S01E05] [720p] [SKTS]', 'Pionek [S01E05] [1080p]', 'Pionek [S01E06] [Finał] [720p]',
         'Pionek [S01E01-E06] [720p]', 'Pionek (2026) (S01E01-02) [1080p]', 'Pionek - Zbrodnia jest grą / Pawn (2013) [720p]', 'Pionek / Pawn Sacrifice (2014) [720p]', 'Pionek proroctwa [S01E01]', 'Pionek (2026) [1080p]']


class Klient:
    pytania = []

    def __init__(self, *a):
        pass

    def search(self, q, page=1, per_page=100, category=None):
        self.pytania.append((q, page))
        return {'total': len(LISTA), 'results': [{'id': i + 1, 'name': n, 'category_id': 829, 'size': 10 ** 9, 'seeds': i, 'leech': 1, 'pub_date': 5} for i, n in enumerate(LISTA)]}

    def download(self, i):
        self.pytania.append(('plik', i))
        return b'd'


class Seriale(unittest.TestCase):
    def setUp(self):
        for x in (seriale.opisy, seriale.wyniki, seriale.pliki, seriale.sezony_tmdb, Klient.pytania):
            x.clear()

    def test_nazwy(self):
        for n, (s, o) in NAZWY.items():
            w = rozpoznaj(n)
            self.assertEqual((w['sezony'], w['odcinki']), (s, o), n)
        self.assertTrue(rozpoznaj('Kierunek Noc - Wszystkie sezony - [NF]')['wszystko'])

    def test_tytuly(self):
        biuro = opis(-1, ['Biuro', 'The Office'], ['US'], (2004, 2014))
        polskie = opis(-2, ['The Office PL'], ['PL'], (2020, 2027))
        tron = opis(-3, ['Gra o tron', 'Game of Thrones'], ['US'], (2010, 2020))
        kiepscy = opis(-8, ['Świat według Kiepskich'], lata=(1998, 2023))
        for s, n, kat, w in ((kiepscy, 'Świat według Kiepskich S 05- 13 (2003-2007) [480p]', 922, 2), (kiepscy, 'Świat według Kiepskich *ROK NN* [SNN 2] [E01-12]', 829, 2),
                             (biuro, 'Biuro / The Office US (2005) [Sezon 1]', 922, 2), (biuro, 'Biuro / The Office UK (2001) [Sezon 1]', 922, 0), (biuro, 'Biuro - The Office *2005-2013* [Sezon 01-09]', 922, 2),
                             (biuro, 'The Office PL (2021) [S04E09]', 829, 0), (biuro, 'The Office PL [S04E09]', 829, 0), (biuro, 'The Office (2024) [Sezon 1]', 922, 0), (biuro, 'The Office [Sezon 1] [AMZN]', 922, 2),
                             (polskie, 'The.Office PL *2021* ((SEZON 1))', 922, 2), (polskie, 'The Office [Sezon 1] [AMZN]', 922, 0), (tron, 'Gra o tron: Ród smoka / House of the Dragon *2024* [S02E01]', 922, 0),
                             (tron, 'Gra o tron/Game of Thrones (2011-2019) [Sezon 02 ]', 922, 2), (tron, 'Game.of.Thrones.S01E02.PL.1080p', 922, 2), (tron, 'Gra o tron - Ród smoka [S01]', 922, 1),
                             (opis(-4, ['1923'], ['US'], (2021, 2026)), '1923 [S01E02] [1080p]', 922, 2), (opis(-5, ['M*A*S*H'], ['US'], (1971, 1984)), 'M*A*S*H - MASH [1972] [Season S01-11]', 922, 2),
                             (opis(-6, ['Chirurdzy', "Grey's Anatomy"], ['US'], (2004, 2027)), 'Chirurdzy-Greys Anatomy S020E02 1080p', 922, 2), (opis(-7, ['9-1-1'], ['US'], (2017, 2027)), '9-1-1: Ratownicy / 9-1-1 *2022* [S06E07]', 922, 2)):
            self.assertEqual(seriale.tytul_pasuje(n, rozpoznaj(n)['miejsce'], kat, s), w, n)

    def pokaz(self, **d):
        odc = [{'nr': n, 'tytul': 'Odc. %d' % n, 'data': '2026-09-10'} for n in range(1, 7)]
        plik = mock.Mock(is_file=lambda: True, read_text=lambda: '[1,2,3,4]')
        with mock.patch.object(seriale, 'serial', lambda i: PIONEK), mock.patch.object(seriale, 'odcinki_sezonu', lambda *a: list(odc)), mock.patch.object(seriale.kino_ex, 'ExTorrenty', Klient), \
                mock.patch.object(seriale.kino_ex, 'CONFIG', plik), mock.patch.object(seriale.historia, 'jellyfin', lambda: {'a': {'serial': True, 'tytul': 'Pionek', 'oryginal': '', 'rok': 2026, 'odcinki': {(1, 2)}}}):
            return seriale.dodaj(None, d) if 'torrent' in d else seriale.pokaz(dict(d, id=PIONEK['id']))

    def test_uklad(self):
        w = self.pokaz()
        r = lambda rodzaj: [LISTA[t['id'] - 1] for t in w['torrenty'] if t['rodzaj'] == rodzaj]
        self.assertEqual(w['sezon'], 1)
        self.assertEqual(r('sezon'), [LISTA[5], LISTA[1], LISTA[0]])  # wszystkie odcinki w zakresie to caly sezon; pusty seed na koncu
        self.assertEqual({(LISTA[t['id'] - 1], tuple(t['odcinki'])) for t in w['torrenty'] if t['rodzaj'] == 'odcinki'}, {(LISTA[2], (5,)), (LISTA[3], (5,)), (LISTA[4], (6,)), (LISTA[6], (1, 2))})
        self.assertEqual(r('inne'), [LISTA[10]])
        self.assertEqual([o['nr'] for o in w['odcinki'] if o['mam']], [2])
        self.pokaz()
        self.assertEqual(Klient.pytania, [('pionek', 1)])  # drugi raz z pamieci
        self.assertRaises(Blad, self.pokaz, sezon=2)

    def test_pytanie_z_polskimi_literami(self):
        s = opis(-9, ['Świat według Kiepskich'], sezony=((1, 6), (2, 6)))
        with mock.patch.object(seriale, 'klient', Klient):
            seriale.szukaj(s, 1)
        self.assertEqual([q for q, _ in Klient.pytania], ['świat według kiepskich', 'swiat wedlug kiepskich'])

    def test_numeracja_bez_sezonow(self):
        s = opis(-9, ['M jak miłość'], sezony=((1, 10), (2, 10)))
        x = {'sezony': [], 'wszystko': False, 'odcinki': [12, 13], 'pewne': True}
        od = lambda a: [{'nr': n} for n in range(a, a + 10)]
        self.assertEqual(seriale.przydziel(x, s, 2, od(11)), ('odcinki', [12, 13], True))
        self.assertEqual(seriale.przydziel(x, s, 2, od(1)), ('odcinki', [2, 3], False))
        self.assertIsNone(seriale.przydziel(x, s, 1, od(1)))

    def test_dodawanie(self):
        self.assertRaises(Blad, self.pokaz, id=PIONEK['id'], torrent=3, tag='A')  # najpierw wyniki
        self.pokaz()
        with mock.patch.object(seriale.torrenty, 'dodaj', lambda qb, d: d):
            self.pokaz(id=PIONEK['id'], torrent=3, tag='A')
            d = self.pokaz(id=PIONEK['id'], torrent=3, tag='A', mimo=True)
            self.assertRaises(Blad, self.pokaz, id=PIONEK['id'], torrent=99, tag='A')
        self.assertEqual((d['tag'], d['tresc'], d['mimo']), ('A', 'ZA==', True))
        self.assertEqual(Klient.pytania.count(('plik', 3)), 1)  # pytanie o duplikat nie pobiera drugi raz


if __name__ == '__main__':
    unittest.main()
