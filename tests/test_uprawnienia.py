"""Uruchamianie zgod administratora przyciskiem. Zamiast sudo dziala maly program w Pythonie."""
import json, os, subprocess, sys, tempfile, time, unittest
from unittest import mock

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools')]
import atrapy
atrapy.wstaw()
from bakaj.core.bledy import Blad
from bakaj.services import uprawnienia as U

HASLO = 'Tajne-haslo-1'
SUDO = '''import sys
h = sys.stdin.readline().rstrip("\\n")
if h == "nie-admin":
    print("hartall is not in the sudoers file."); sys.exit(1)
if h != %r:
    print("Sorry, try again.\\nsudo: no password was provided\\nsudo: 1 incorrect password attempt"); sys.exit(1)
print(%r); print("Pracuje"); print(%r)
sys.exit(%d)'''
POPEN = subprocess.Popen


class Uprawnienia(unittest.TestCase):
    def setUp(self):
        U.zle.clear()
        U.stan_pracy.update(trwa=False, co='', linie=[], ok=None)
        self.wywolania = []

    def uruchom(self, d, ostatnia='GOTOWE.', kod=0, zajety=''):
        def popen(a, **k):
            self.wywolania.append((a, k))
            return POPEN([sys.executable, '-c', SUDO % (HASLO, U.START, ostatnia, kod)], **k)
        with mock.patch.object(U.subprocess, 'Popen', popen):
            w = U.uruchom(d, lambda: zajety)
            for _ in range(200):
                if not U.stan_pracy['trwa']:
                    break
                time.sleep(.02)
            return w

    def odmowa(self, d, tekst, **k):
        with self.assertRaises(Blad) as e:
            self.uruchom(d, **k)
        self.assertIn(tekst, str(e.exception))

    def test_dobre_haslo(self):
        w = self.uruchom({'co': 'jellyfin', 'haslo': HASLO})
        p = U.postep()
        self.assertEqual((p['ok'], p['trwa'], p['co'], p['linie']), (True, False, 'jellyfin', ['Pracuje', 'GOTOWE.']))
        a, k = self.wywolania[0]
        self.assertEqual(a[0], 'sudo')
        self.assertTrue(a[-1].endswith('jellyfin-dyski.sh'))
        self.assertIn('-k', a)
        self.assertNotIn(HASLO, json.dumps([a, w, p, U.stan_pracy]) + repr(k['env']))

    def test_blad_skryptu(self):
        self.uruchom({'co': 'dyski', 'haslo': HASLO}, 'Nie ma internetu.', 1)
        self.assertEqual((U.postep()['ok'], U.postep()['linie'][-1]), (False, 'Nie ma internetu.'))

    def test_zle_haslo_i_przerwa(self):
        for _ in range(U.PROBY):
            self.odmowa({'co': 'smb', 'haslo': 'zle'}, 'Złe hasło do Raspberry Pi')
        self.assertFalse(U.stan_pracy['trwa'])
        self.odmowa({'co': 'smb', 'haslo': HASLO}, 'Za dużo złych haseł')
        self.assertEqual(len(self.wywolania), U.PROBY)

    def test_bez_praw(self):
        self.odmowa({'co': 'smb', 'haslo': 'nie-admin'}, 'nie ma praw administratora')
        self.assertEqual(U.zle, [])

    def test_tylko_znane_zmiany(self):
        for co in ('', None, 'x', '../jellyfin-dyski.sh', 'kopiuj', ['smb']):
            self.odmowa({'co': co, 'haslo': HASLO}, 'Nieznana zmiana')
        for haslo in ('', None, 5, 'a\nb', 'x' * 600):
            self.odmowa({'co': 'smb', 'haslo': haslo}, 'Wpisz hasło')
        self.assertEqual(self.wywolania, [])

    def test_zajety(self):
        self.odmowa({'co': 'jellyfin', 'haslo': HASLO}, 'Na telewizorze trwa film.', zajety='Na telewizorze trwa film.')
        U.stan_pracy['trwa'] = True
        self.odmowa({'co': 'jellyfin', 'haslo': HASLO}, 'jeszcze trwa')
        self.assertEqual(self.wywolania, [])

    def test_skrypty_sa_w_paczce(self):
        for s in U.SKRYPTY.values():
            self.assertTrue(os.path.isfile(os.path.join(KORZEN, 'panel', s)), s)
        self.assertEqual(U.TU, os.path.join(KORZEN, 'panel'))

    @unittest.skipUnless(os.path.exists('/bin/sh') or os.environ.get('MSYSTEM'), 'brak sh')
    def test_skrypt_nie_widzi_hasla(self):
        """Prawdziwe opakowanie sh: po znaczniku skrypt ma puste wejscie, choc haslo zostalo na wejsciu (sudo bez pytania)."""
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 's.sh')
            open(p, 'w', newline='\n').write('if read -r x; then echo "WIDZE $x"; else echo PUSTE; fi\n')
            r = subprocess.run(['sh', '-c', 'echo %s; exec sh "$0" </dev/null' % U.START, p], input=HASLO + '\n', capture_output=True, text=True)
        self.assertEqual(r.stdout.split(), [U.START, 'PUSTE'])


if __name__ == '__main__':
    unittest.main()
