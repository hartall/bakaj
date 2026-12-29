"""Integracje: stany polaczen, pamiec wynikow i zapis klucza TMDB. Bez polaczen z siecia."""
import os, sys, tempfile, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
with mock.patch('threading.Thread.start'):
    from bakaj.services import integracje as I
from bakaj.core.bledy import Blad

KLUCZ = '0123456789abcdef' * 2


class Integracje(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.t = t.name
        for m in (mock.patch.object(I, 'PLIK', os.path.join(self.t, 'i.json')), mock.patch.object(I, 'DANE', self.t),
                  mock.patch.object(I, 'wyniki', {}), mock.patch.object(I, 'trwa', set()),
                  mock.patch.object(I, '_uruchom', lambda i, qb: (self.poszly.append(i), I._sprawdz(i, qb)))):
            m.start()
            self.addCleanup(m.stop)
        self.poszly = []

    def ustaw(self, **b):
        m = mock.patch.object(I, 'BADANIA', {k: (f, 100, 10, znak) for k, (f, znak) in b.items()})
        m.start()
        self.addCleanup(m.stop)

    def stany(self):
        return {x['id']: (x['stan'], x['pasek']) for x in I.stan(None)['integracje']}

    def test_pamiec_i_zmiana_ustawien(self):
        znak = [1]
        self.ustaw(tmdb=(lambda qb: ('ok', ''), lambda: znak[0]), wtyczki=(lambda qb: ('brak', ''), None))
        self.assertEqual(self.stany()['tmdb'][0], 'czeka')
        self.assertEqual(self.stany(), {'tmdb': ('ok', True), 'wtyczki': ('brak', False)})
        self.assertEqual(self.poszly, ['tmdb', 'wtyczki'])
        znak[0] = 2
        self.assertEqual(self.stany()['tmdb'][0], 'czeka')
        self.assertEqual(self.poszly, ['tmdb', 'wtyczki', 'tmdb'])

    def test_blad_nie_ujawnia_tresci(self):
        def zle(qb):
            raise RuntimeError('klucz=' + KLUCZ)
        self.ustaw(omdb=(zle, None))
        with mock.patch('sys.stderr') as e:
            I.stan(None)
        self.assertNotIn(KLUCZ, str(I.wyniki) + str(e.mock_calls))
        self.assertEqual(I.wyniki['omdb']['stan'], 'blad')

    def test_pasek(self):
        I.pokazuj({'id': 'omdb', 'tak': False})
        I.pokazuj({'id': 'wtyczki', 'tak': True})
        self.ustaw(omdb=(lambda qb: ('brak', ''), None), wtyczki=(lambda qb: ('brak', ''), None))
        self.assertEqual({k: v[1] for k, v in self.stany().items()}, {'omdb': False, 'wtyczki': True})
        self.assertRaises(Blad, I.pokazuj, {'id': 'x', 'tak': True})

    def test_klucz_tmdb(self):
        plik = os.path.join(self.t, 'tmdb.key')
        with mock.patch.object(I.nazwij, 'KEY', plik), mock.patch.object(I.nazwij, 'api') as api:
            for k in ('', 'abc', 'eyJhbGciOi', KLUCZ + '0'):
                self.assertRaises(Blad, I.klucz_tmdb, {'klucz': k})
            api.assert_not_called()
            api.side_effect = I.nazwij.Niepewne('TMDB odpowiedzial kodem 401')
            self.assertRaises(Blad, I.klucz_tmdb, {'klucz': KLUCZ})
            self.assertFalse(os.path.exists(plik))
            api.side_effect = None
            I.klucz_tmdb({'klucz': ' ' + KLUCZ + ' '})
            with open(plik) as f:
                self.assertEqual(f.read().strip(), KLUCZ)

    def test_jellyfin(self):
        odp = {'/System/Info/Public': {}, '/Users/Me': {'Name': 'Rodzic'}}
        with mock.patch.object(I.jellyfin, 'api', lambda m, s, **k: odp[s]), mock.patch.object(I.jellyfin, 'zapisane', dict):
            self.assertEqual(I._jellyfin(None)[0], 'brak')
        with mock.patch.object(I.jellyfin, 'api', lambda m, s, **k: odp[s]), mock.patch.object(I.jellyfin, 'zapisane', lambda: {'token': 'x'}):
            self.assertEqual(I._jellyfin(None), ('ok', 'Połączono z kontem Rodzic.'))

    def test_powitanie_tylko_raz(self):
        self.ustaw(tmdb=(lambda qb: ('brak', ''), None))
        self.assertIs(I.stan(None)['powitanie'], True)
        I.pokazuj({'id': 'tmdb', 'tak': False})
        I.powitanie({})
        self.assertIs(I.stan(None)['powitanie'], False)
        self.assertEqual(self.stany()['tmdb'][1], False)


if __name__ == '__main__':
    unittest.main()
