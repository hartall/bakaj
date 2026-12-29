"""Listy filmow zapisywane na dysku i limit miejsca na okladki. Nic nie laczy sie z internetem."""
import json, os, subprocess, sys, tempfile, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBA = '''
import json, os, sys, time
sys.path[:0] = [%r, %r]
import atrapy
atrapy.wstaw()
import kino, nazwij
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import LISTY
w, pytania, awaria = {}, [], [False]
def api(sciezka, **p):
    if awaria[0]:
        raise nazwij.Niepewne('brak polaczenia')
    if sciezka.startswith('/discover'):
        pytania.append(p.get('with_watch_providers', 'kino'))
        return {'results': [{'id': 7, 'title': 'Film', 'overview': 'o', 'release_date': '2026-01-02', 'genre_ids': [1], 'popularity': 5}] if p.get('with_genres') != 2 else [], 'total_pages': 1, 'total_results': 1}
    if sciezka.startswith('/genre'):
        return {'genres': [{'id': 1, 'name': 'Akcja'}, {'id': 2, 'name': 'Pusty'}]}
    return {'results': [{'provider_id': 8, 'provider_name': 'A'}, {'provider_id': 9, 'provider_name': 'B'}]}
nazwij.api = api
P = {'co': 'vod', 'type': 'movie', 'providers': [8, 9]}
pierwsza = kino.tv_lista(P)
druga = kino.tv_lista(dict(P, providers=[9, 8]))
w['taka sama'], w['pytan'] = pierwsza == druga, len(pytania)
kino.oznaczone = lambda: {'7': {'stan': 'chce'}}
kino.moje = lambda: {'t:7'}
kino.trafienia.clear()
f = kino.tv_lista(P)['results'][0]
w['biezacy stan'] = [f['stan'], f['mam'], len(pytania), kino.trafienia['7']['gatunki'], 'skad' in kino.trafienia['7']]
kino.tv_lista({'co': 'kina'})
w['inne filtry'] = len(pytania)
def postarz(ile):
    for n in os.listdir(LISTY):
        os.utime(os.path.join(LISTY, n), (time.time() - ile,) * 2)
postarz(90000)
kino.tv_lista(P)
w['po dobie'] = len(pytania)
postarz(90000)
awaria[0] = True
w['bez internetu'] = len(kino.tv_lista(P)['results'])
postarz(8 * 86400)
try:
    kino.tv_lista(P)
except Blad:
    w['za stara'] = 'blad'
awaria[0] = False
n = len(os.listdir(LISTY))
kino.tv_lista(dict(P, genre=2))
w['pusta nie zapisana'] = len(os.listdir(LISTY)) == n
kino.ILE_LIST = 3
for r in range(2001, 2008):
    kino.tv_lista(dict(P, rok=r))
w['plikow'] = len(os.listdir(LISTY))
w['zle'] = 0
for z in ({'co': 'vod', 'providers': [[1]]}, {'co': 'vod', 'providers': 5}, {'co': 'x'}, {}, {'co': 'kina', 'genre': {'a': 1}}, {'co': 'kina', 'page': True}, {'co': 'vod', 'providers': [1, 'a']}, {'co': 'kina', 'rok': [1]}):
    try:
        kino.tv_lista(z)
    except Blad:
        w['zle'] += 1
k = os.path.join(os.path.dirname(LISTY), 'okladki')
os.makedirs(k)
for i in range(10):
    with open(os.path.join(k, str(i)), 'wb') as f:
        f.write(b'x' * 100)
    os.utime(os.path.join(k, str(i)), (1000 + (i if i else 99),) * 2)  # plik 0 uzyty ostatnio
kino._sprzataj_okladki(k, 1000)
w['w limicie'] = len(os.listdir(k))
kino._sprzataj_okladki(k, 500)
w['ponad limit'] = sorted(os.listdir(k))
zap = []
stare = nazwij.api
nazwij.api = lambda s, **p: (zap.append((s, p.get('with_origin_country'), 'region' in p)) if s.startswith('/discover') else None) or stare(s, **p)
W = {'co': 'wszystko', 'rok': 2020}
for d in (W, dict(W, polskie=True), dict(W, polskie=False), dict(W, type='tv', polskie=True)):
    kino.tv_lista(d)
w['polskie'] = zap
print('WYNIK' + json.dumps(w))
'''


class Listy(unittest.TestCase):
    def test_listy_i_okladki(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, '-B', '-c', PROBA % (os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'))], capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, HOME=t, USERPROFILE=t, PANEL_DANE=t, PANEL_TAJNE=t, XDG_RUNTIME_DIR=t, PYTHONIOENCODING='utf-8'), timeout=60)
        self.assertIn('WYNIK', r.stdout, r.stderr[-2000:])
        w = json.loads(r.stdout.split('WYNIK')[1])
        film, serial = '/discover/movie', '/discover/tv'  # trzecie pytanie (bez polskich) bierze liste z dysku, serial nie pyta o kina
        self.assertEqual(w.pop('polskie'), [[film, None, True], [film, None, False], [film, 'PL', True], [film, 'PL', False], [serial, 'PL', False]])
        self.assertEqual(w, {'taka sama': True, 'pytan': 1, 'biezacy stan': ['chce', True, 1, ['Akcja'], False], 'inne filtry': 2, 'po dobie': 3, 'bez internetu': 1, 'za stara': 'blad',
                             'pusta nie zapisana': True, 'plikow': 3, 'zle': 8, 'w limicie': 10, 'ponad limit': ['0', '7', '8', '9']})


if __name__ == '__main__':
    unittest.main()
