"""Powod, dla ktorego nie mozna teraz zainstalowac aktualizacji."""
import os, sys, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
import jezyk
from bakaj.core.bledy import Blad
with mock.patch('threading.Thread.start'):
    from bakaj.services import przeglad

SKAN = {'typ': 'skan', 'postep': .502, 'zostalo': 3837}


class Zajety(unittest.TestCase):
    def stan(self, praca=None, zadania=(), nazwy=False, gra=False, system=False):
        d = przeglad.dyski
        with mock.patch.object(d, 'trwa', lambda: praca is not None), mock.patch.object(d, 'praca', praca or {}), mock.patch.object(przeglad, 'do_zrobienia', lambda: list(zadania)), \
                mock.patch.dict(przeglad.praca.stan, trwa=nazwy), mock.patch.object(przeglad.telewizor, 'stan', lambda x: {'gra': gra}), mock.patch.object(przeglad.instalacja, 'trwa', lambda: system):
            return przeglad.zajety(), przeglad.zajety_przed_aktualizacja()

    def test_powody(self):
        self.assertEqual(self.stan(), ({'powod': '', 'przerwij': ''}, ''))
        self.assertEqual(self.stan(SKAN)[0], {'powod': 'Trwa skan powierzchni dysku: 50%, jeszcze około 64 min.', 'przerwij': 'skan'})
        self.assertEqual(self.stan({'typ': 'skan', 'postep': 0})[0]['powod'], 'Trwa skan powierzchni dysku.')
        self.assertEqual(self.stan({'typ': 'predkosc'})[0]['przerwij'], 'predkosc')
        self.assertEqual(self.stan({'typ': 'zmiany'})[0]['przerwij'], '')  # zmian na dyskach nie wolno przerywac
        for k, t in (({'zadania': ['1']}, 'kopiowanie'), ({'nazwy': True}, 'nazw'), ({'gra': True}, 'telewizorze'), ({'system': True}, 'systemu')):
            self.assertIn(t, self.stan(**k)[0]['powod'])

    def test_komunikat_po_hasle(self):
        a = przeglad.aktualizacja
        with mock.patch.object(a, 'wynik', dict), mock.patch.object(a.kopia, 'stan_pliku', dict):
            with self.assertRaisesRegex(Blad, 'skan powierzchni dysku: 50%.*Hasło jest poprawne') as e:
                a.wgraj({'id': 'x'}, lambda: None, lambda: self.stan(SKAN)[1], None)
            with self.assertRaisesRegex(Blad, 'Złe hasło'):  # zle haslo dalej jest zlym haslem
                a.wgraj({'id': 'x'}, mock.Mock(side_effect=Blad('Złe hasło do panelu.')), lambda: self.stan(SKAN)[1], None)
        self.assertEqual(jezyk.zdanie(str(e.exception)), "You can't install the update right now. Disk surface scan in progress: 50%, about 64 min left. The password is correct.")


if __name__ == '__main__':
    unittest.main()
