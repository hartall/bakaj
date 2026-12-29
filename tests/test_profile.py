"""Profile z telewizora: dostep dziecka, PIN i konto uzywane w Jellyfinie. Jellyfin jest zastepczy, nic nie laczy sie z siecia."""
import json, os, subprocess, sys, tempfile, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBA = '''
import json, os, sys, threading, contextvars
sys.path[:0] = [%r, %r]
import atrapy
atrapy.wstaw()
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import TAJNE, DANE
from bakaj.integrations import jellyfin
import biblioteka, profile_tv as p
from bakaj.api import strona, trasy
os.makedirs(DANE, exist_ok=True)
A, B, F1, F2 = 'a' * 32, 'b' * 32, '1' * 32, '2' * 32
w, pytania, uniewaznione = {}, [], []
def api(metoda, sciezka, dane=None, timeout=20, **q):
    n = jellyfin.naglowek()
    kto = 'dziecko' if 'Token="tb"' in n else 'glowne' if 'Token="ta"' in n else 'nikt'
    pytania.append([kto, metoda, sciezka])
    if sciezka == '/Users':
        assert kto == 'glowne'
        return [{'Id': B, 'Name': 'Dziecko', 'Policy': {'IsAdministrator': False}}, {'Id': A, 'Name': 'Rodzic', 'Policy': {'IsAdministrator': True}},
                {'Id': 'c' * 32, 'Name': 'Wylaczone', 'Policy': {'IsDisabled': True}}]
    if sciezka == '/Users/Me':
        if uniewaznione:
            raise Blad('Połącz BAKAJ z Jellyfinem.')
        return {}
    if sciezka == '/QuickConnect/Initiate':
        assert kto == 'nikt'
        return {'Code': '123', 'Secret': 's'}
    if sciezka == '/QuickConnect/Authorize':
        assert (kto, q) == ('glowne', {'code': '123', 'userId': B})
        return True
    if sciezka == '/Users/AuthenticateWithQuickConnect':
        return {'AccessToken': 'tb', 'User': {'Id': B}}
    if sciezka == '/Items':
        assert (kto, q['userId']) == ('dziecko', B)
        return {'Items': [{'Id': F1}]}
    raise AssertionError(sciezka)
jellyfin.api = p.api = api
jellyfin.zapamietaj('ta', A)
biblioteka.stan = lambda: {'czas': 1, 'filmy': [{'id': F1}, {'id': F2}, {'id': None}], 'seriale': [{'id': F2}], 'foldery': ['Filmy Tata'], 'duplikaty': [1]}
def blad(f, *a):
    try:
        f(*a)
    except Blad as e:
        return str(e)
class Z:
    telewizor, kod = True, None
    def __init__(self, metoda, tv=True):
        self.command, self.telewizor = metoda, tv
    def odpowiedz(self, kod, d):
        self.kod = kod
def wolno(metoda, adres, tv=True):
    return strona.Strona.wolno(Z(metoda, tv), adres)

w['start'] = p.stan({})
w['wszystko dla rodzica'] = wolno('POST', '/api/biblioteka-film-usun') and len(p.biblioteka()['filmy'])
l = p.lista({})
w['profile'] = [[u['nazwa'], u['pelny']] for u in l['profile']], l['czynny'] == A, l['pin']
w['bez pinu'] = blad(p.wybierz, {'id': B}), p.ograniczony()
w['zle piny'] = [blad(p.ustaw_pin, {'pin': x}) for x in ('123', '12345', 1234, '12a4', '\\u0661\\u0662\\u0663\\u0664', None)]
p.ustaw_pin({'pin': '4821'})
w['pin jawny'] = '4821' in open(p.PIN, encoding='utf-8').read()
w['dziecko'] = p.wybierz({'id': B})
wolno('GET', '/api/biblioteka')
w['biblioteka dziecka'] = p.biblioteka()
w['konto dziecka'] = jellyfin.konto() == B
u = []
t = threading.Thread(target=contextvars.copy_context().run, args=(lambda: u.append(jellyfin.konto()),))
t.start(); t.join()
w['odtwarzacz'] = u == [B]
w['otwarte'] = sorted([m, a] for m, z in (('GET', {**trasy.GET, **trasy.GET_Z}), ('POST', {**trasy.POST, **trasy.POST_Z})) for a in z if wolno(m, a))
w['komputer'] = wolno('POST', '/api/biblioteka-film-usun', False)
w['zly pin'] = [blad(p.wybierz, {'id': A, 'pin': x}) for x in ('0000', None, 4821, '', '1111')]
w['blokada'] = blad(p.wybierz, {'id': A, 'pin': '4821'})
w['nadal dziecko'] = p.ograniczony()
p.pomylki['do'] = 0
w['rodzic'] = p.wybierz({'id': A, 'pin': '4821'})
wolno('GET', '/api/biblioteka')
w['po powrocie'] = jellyfin.konto() == A, len(p.biblioteka()['filmy'])
pytania.clear()
p.wybierz({'id': B})
w['ten sam token'] = not any('QuickConnect' in x[2] for x in pytania)
p.wybierz({'id': A, 'pin': '4821'})
uniewaznione.append(1)
p.wybierz({'id': B})
w['nowy token'] = any('QuickConnect' in x[2] for x in pytania)
os.remove(p.TOKENY)
wolno('GET', '/api/biblioteka')
w['bez tokenu'] = blad(p.biblioteka)
print(json.dumps(w))
''' % (os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'))


class Profile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            r = subprocess.run([sys.executable, '-B', '-c', PROBA], capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, HOME=t, USERPROFILE=t, PANEL_DANE=t + '/dane', PANEL_TAJNE=t + '/tajne', PYTHONIOENCODING='utf-8'))
        assert not r.returncode, r.stderr[-3000:]
        cls.w = json.loads(r.stdout.splitlines()[-1])

    def test_rodzic(self):
        w = self.w
        self.assertEqual(w['start'], {'czynny': None, 'ograniczony': False})
        self.assertEqual(w['wszystko dla rodzica'], 3)
        self.assertEqual(w['profile'], [[['Rodzic', True], ['Dziecko', False]], True, False])
        self.assertTrue(w['komputer'])

    def test_dziecko(self):
        w = self.w
        self.assertTrue(w['dziecko']['ograniczony'])
        self.assertEqual(w['biblioteka dziecka'], {'czas': 1, 'filmy': [{'id': '1' * 32}], 'seriale': [], 'foldery': [], 'duplikaty': []})
        self.assertTrue(w['konto dziecka'] and w['odtwarzacz'])
        self.assertIn('Połącz', w['bez tokenu'])

    def test_adresy(self):
        """Pelna lista adresow otwartych dla dziecka. Nowy adres nie moze sie tu pojawic przez przypadek."""
        post = 'jf-film jf-moje jf-obejrzany jf-odtworz jf-podobne jf-postep jf-sasiednie jf-stan jf-tv-graj jf-tv-stan jf-tv-stop jf-ulubiony pogoda tv-profil tv-profil-wybierz tv-profile waluty'
        self.assertEqual(self.w['otwarte'], sorted([['GET', '/api/' + a] for a in ('biblioteka', 'stan', 'tv-background')] + [['POST', '/api/' + a] for a in post.split()]))

    def test_pin(self):
        w = self.w
        self.assertEqual(w['bez pinu'], ['Najpierw ustaw PIN.', False])
        self.assertEqual(w['zle piny'], ['PIN ma mieć 4 cyfry.'] * 6)
        self.assertFalse(w['pin jawny'])
        self.assertEqual(w['zly pin'], ['Zły PIN.'] * 5)
        self.assertIn('Za dużo prób', w['blokada'])
        self.assertTrue(w['nadal dziecko'])
        self.assertFalse(w['rodzic']['ograniczony'])
        self.assertEqual(w['po powrocie'], [True, 3])

    def test_token(self):
        self.assertTrue(self.w['ten sam token'] and self.w['nowy token'])


if __name__ == '__main__':
    unittest.main()
