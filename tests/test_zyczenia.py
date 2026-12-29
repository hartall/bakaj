"""Lista zyczen: cofniecie usuniecia i data premiery w polskich kinach."""
import os, sys, tempfile, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
with mock.patch('threading.Thread.start'):
    import kino


class Zyczenia(unittest.TestCase):
    def test_usun_i_cofnij(self):
        film = {'id': -304490, 'tytul': 'Pionek', 'data': '2026-09-10'}
        zapis = {'-304490': {'stan': 'chce', 'film': film, 'kiedy': 1, 'etap': None}}
        with tempfile.TemporaryDirectory() as t, mock.patch.object(kino, 'oznaczone', lambda: zapis), mock.patch.object(kino, 'zapisz_oznaczone', lambda o: None), mock.patch.object(kino, 'trafienia', {}), \
                mock.patch.object(kino.kino_ex, 'cache', lambda: kino.kino_ex.Path(t) / 'x.json'), mock.patch.object(kino, 'sprawdz_dostep', side_effect=kino.nazwij.Niepewne('brak sieci')):
            self.assertEqual(kino.oznacz({'id': film['id'], 'stan': ''})['chce'], 0)
            self.assertEqual(kino.oznacz({'id': film['id'], 'stan': 'chce'})['chce'], 1)
        self.assertEqual(zapis['-304490']['film'], film)

    def test_premiera_w_polsce(self):
        def g(*daty):
            return kino.dostep({'watch/providers': {'results': {}}, 'release_dates': {'results': [{'iso_3166_1': k, 'release_dates': [{'release_date': d + 'T00:00:00.000Z', 'type': t}]} for k, d, t in daty]}})['premiera']
        self.assertEqual(g(('US', '2021-01-01', 3), ('PL', '2021-08-27', 3), ('PL', '2022-02-04', 4)), '2021-08-27')
        self.assertIsNone(g(('US', '2021-01-01', 3), ('PL', '2022-02-04', 4)))


if __name__ == '__main__':
    unittest.main()
