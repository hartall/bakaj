"""Filmy odtwarza tylko telewizor: telefon i komputer nie dostaja ani filmu, ani sterowania telewizorem."""
import json, os, subprocess, sys, tempfile, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROBA = '''
import io, json, sys
sys.path[:0] = [%r, %r]
import atrapy
atrapy.wstaw()
from bakaj.api import sesje, strona, trasy
sesje.znajdz = lambda *a: object()
strona.jf.http.client.HTTPConnection.request = lambda *a, **k: (_ for _ in ()).throw(OSError())  # dalej juz tylko Jellyfin: 502
wolane = []
for p in trasy.TYLKO_TELEWIZOR:
    trasy.POST[p] = lambda d, p=p: wolane.append(p) or True
def pytaj(ip, p, metoda):
    h = strona.Strona.__new__(strona.Strona)
    h.command = metoda.upper()
    h.client_address, h.path, h.headers = (ip, 1), p, {'X-Panel': '1', 'Content-Length': '2'}
    h.rfile, kody = io.BytesIO(b'{}'), []
    h.odpowiedz = lambda kod, *a, **k: kody.append(kod)
    h.obsluz(getattr(h, metoda))
    return kody[0]
I = '0' * 32
film = ['/api/jf-v/videos/%%s/master.m3u8' %% I, '/api/jf-v/Videos/%%s/stream.mp4?Static=true' %% I, '/api/jf-v/videos/%%s/hls1/main/0.ts' %% I, '/api/jf-v/videos/%%s/%%s/subtitles/1/0/stream.vtt' %% (I, I)]
w = {}
for ip in ('192.168.0.5', '192.168.0.30', '127.0.0.1'):
    w[ip] = {'film': sorted({pytaj(ip, p, 'get') for p in film}), 'grafika': pytaj(ip, '/api/jf-v/Items/%%s/Images/Primary?maxWidth=400' %% I, 'get'),
             'obce': pytaj(ip, '/api/jf-v/system/info', 'get'), 'akcje': sorted({pytaj(ip, p, 'post') for p in trasy.TYLKO_TELEWIZOR})}
    w[ip]['wolane'] = len(wolane)
w['adresy'] = sorted(trasy.TYLKO_TELEWIZOR)
print('WYNIK' + json.dumps(w))
'''


class Odtwarzanie(unittest.TestCase):
    def test_tylko_telewizor(self):
        with tempfile.TemporaryDirectory() as t:
            r = subprocess.run([sys.executable, '-B', '-c', PROBA % (os.path.join(KORZEN, 'panel'), os.path.join(KORZEN, 'tools'))], capture_output=True, text=True, encoding='utf-8',
                               env=dict(os.environ, HOME=t, USERPROFILE=t, PANEL_DANE=t, PANEL_TAJNE=t, XDG_RUNTIME_DIR=t, PYTHONIOENCODING='utf-8'), timeout=60)
        self.assertIn('WYNIK', r.stdout, r.stderr[-2000:])
        w = json.loads(r.stdout.split('WYNIK')[1])
        for ip in ('192.168.0.5', '192.168.0.30'):
            self.assertEqual(w[ip], {'film': [403], 'grafika': 502, 'obce': 404, 'akcje': [403], 'wolane': 0})
        self.assertEqual(w['127.0.0.1'], {'film': [502], 'grafika': 502, 'obce': 404, 'akcje': [200], 'wolane': 10})
        self.assertEqual(w['adresy'], ['/api/jf-odtworz', '/api/jf-postep', '/api/jf-sasiednie', '/api/jf-tv-graj', '/api/jf-tv-stan', '/api/jf-tv-stop',
                                       '/api/tv-ekran', '/api/tv-profil', '/api/tv-profil-wybierz', '/api/tv-profile'])


if __name__ == '__main__':
    unittest.main()
