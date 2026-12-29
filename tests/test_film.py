"""Szczegoly filmu dla telewizora: aktorzy, oceny, loga i dostepnosc. TMDB i OMDb sa zastepcze."""
import json, os, subprocess, sys, tempfile, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBA = '''
import json, sys
sys.path[:0] = [%r, %r]
import atrapy
atrapy.wstaw()
import bazy, kino, nazwij
from bakaj.core.bledy import Blad
w, pytania, omdb = {}, [], []
def api(sciezka, **p):
    pytania.append(sciezka)
    if sciezka == '/tv/9':
        return {'overview': '', 'created_by': [{'name': 'Tworca'}], 'number_of_seasons': 3, 'episode_run_time': [], 'aggregate_credits': {'cast': [{'name': 'A', 'roles': [{'character': 'R'}]}]}}
    osoby = [{'name': 'A', 'character': 'R', 'profile_path': '/' + 'a' * 20 + '.jpg'}, {'name': 'B', 'character': None, 'profile_path': '/../zle.jpg'}]
    return {'overview': 'Opis', 'tagline': 'Haslo', 'runtime': 100, 'vote_average': 7.9, 'vote_count': 5, 'imdb_id': 'tt1234567', 'external_ids': {'imdb_id': 'tt1234567'},
            'credits': {'cast': osoby, 'crew': [{'name': 'Rez', 'job': 'Director'}, {'name': 'Kto', 'job': 'Producer'}]}, 'release_dates': {'results': []},
            'videos': {'results': [{'site': 'YouTube', 'type': 'Trailer', 'key': 'k' * 11, 'iso_639_1': 'pl'}]},
            'watch/providers': {'results': {'PL': {'flatrate': [{'provider_name': 'Netflix', 'logo_path': '/' + 'n' * 20 + '.jpg'}], 'rent': [{'provider_name': 'Sklep', 'logo_path': None}]}}}}
nazwij.api = api
w['film bez omdb'] = kino.tv_film({'id': 5})
bazy.konfig = lambda: {'omdb': {'klucz': 'x'}}
bazy.pytaj = lambda *a: omdb.append(1) or {'Response': 'True', 'Ratings': [{'Source': 'Internet Movie Database', 'Value': '8.0/10'}, {'Source': 'Rotten Tomatoes', 'Value': '95%%'}]}
w['oceny'] = kino.tv_film({'id': 5})['oceny'], kino.tv_film({'id': 5})['oceny'], len(omdb)
def awaria(*a):
    raise Blad('limit')
bazy.pytaj = awaria
w['bez ocen'] = kino.tv_film({'id': 6})['oceny']
w['serial'] = kino.tv_film({'id': -9})
k = lambda *l: [{'iso_3166_1': x} for x in l]
w['polska'] = [kino._polska(x) for x in ({'original_language': 'pl', 'production_countries': k('PL', 'FR')}, {'original_language': 'en', 'production_countries': k('PL')},
    {'original_language': 'en', 'production_countries': k('US', 'GB', 'DE', 'FR', 'PL')}, {'original_language': 'en', 'production_countries': k('US')},
    {'original_language': 'pl', 'production_countries': []}, {'original_language': 'pl', 'production_countries': k('US')}, {'origin_country': ['PL'], 'production_countries': None}, {})]
w['zle'] = []
for x in (0, '5', None, True and 1.5):
    try:
        kino.tv_film({'id': x})
    except Blad:
        w['zle'].append(1)
print(json.dumps(w))
''' % (os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'))


class Film(unittest.TestCase):
    def test_film(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
            r = subprocess.run([sys.executable, '-B', '-c', PROBA], capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, HOME=t, USERPROFILE=t, PANEL_DANE=t + '/dane', PANEL_TAJNE=t + '/tajne', PYTHONIOENCODING='utf-8'))
        self.assertFalse(r.returncode, r.stderr[-3000:])
        w = json.loads(r.stdout.splitlines()[-1])
        f = w['film bez omdb']
        self.assertEqual(f['obsada'], [{'imie': 'A', 'rola': 'R', 'foto': 'a' * 20 + '.jpg'}, {'imie': 'B', 'rola': '', 'foto': ''}])
        self.assertEqual((f['rezyseria'], f['minuty'], f['zwiastun'], f['oceny']), (['Rez'], 100, 'k' * 11, []))
        self.assertEqual((f['gdzie']['abonament'], f['gdzie']['sklep'], f['loga']), (['Netflix'], ['Sklep'], {'Netflix': 'n' * 20 + '.jpg', 'Sklep': ''}))
        o = [['IMDb', '8.0/10'], ['Rotten Tomatoes', '95%']]
        self.assertEqual(w['oceny'], [o, o, 1])
        self.assertEqual(w['bez ocen'], [])
        self.assertEqual((w['polska'], f['polska']), (['tak', 'tak', 'wspol', '', 'tak', '', 'tak', ''], ''))
        s = w['serial']
        self.assertEqual((s['rezyseria'], s['sezony'], s['obsada'][0]['rola'], s['gdzie']['etap']), (['Tworca'], 3, 'R', 0))
        self.assertEqual(len(w['zle']), 4)


if __name__ == '__main__':
    unittest.main()
