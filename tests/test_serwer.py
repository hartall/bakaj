"""Prawdziwy start panel.py (HTTPS, przekierowanie z http, zadania w tle) w osobnym procesie, na pustych danych i innym porcie."""
import http.client, json, os, re, shutil, socket, ssl, subprocess, sys, tempfile, time, unittest

KORZEN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPENSSL = shutil.which('openssl') or shutil.which(r'C:\Program Files\Git\usr\bin\openssl.exe')
START = '''
import json, runpy, sys, threading
sys.path[:0] = [%(panel)r, %(tools)r]
import atrapy
atrapy.wstaw()
start, petle = threading.Thread.start, []
def zapisz(self):  # petle sa tylko zapisywane, dzialaja jedynie watki serwera
    if 'process_request_thread' in repr(self._target):
        return start(self)
    petle.append(self.name)
    with open(%(petle)r, 'w') as f:
        json.dump(petle, f)
threading.Thread.start = zapisz
runpy.run_path(%(plik)r, run_name='__main__')
'''
PETLE = {'kino', 'lista zyczen', 'premiery', 'jellyfin', 'roje', 'kolejka', 'siec', 'kopia', 'logi', 'monitor', 'wtyczki', 'plany'}


@unittest.skipUnless(OPENSSL, 'potrzebne openssl')
class Start(unittest.TestCase):
    def setUp(self):
        t = self.t = tempfile.mkdtemp(prefix='bakaj-start-')
        self.addCleanup(shutil.rmtree, t, True)
        panel = os.path.join(t, 'qbittorrent')
        shutil.copytree(os.path.join(KORZEN, 'panel'), panel, ignore=shutil.ignore_patterns('__pycache__', '*.db', '*.json', '*.log', '*.mp4'))
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            self.port = s.getsockname()[1]
        plik = os.path.join(panel, 'panel.py')
        with open(plik, encoding='utf-8') as f:
            kod, ile = re.subn(r'(?m)^PORT = \d+', 'PORT = %d' % self.port, f.read())  # ten sam wzor, ktorego szuka aktualizuj.py
        self.assertEqual(ile, 1)
        with open(plik, 'w', encoding='utf-8') as f:
            f.write(kod)
        tls = os.path.join(t, '.config', 'media-panel', 'tls8090')
        for p in (tls, os.path.join(t, 'dane')):
            os.makedirs(p)
        subprocess.run([OPENSSL, 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '2', '-subj', '//CN=localhost' if os.name == 'nt' else '/CN=localhost',
                        '-keyout', tls + '/panel.key', '-out', tls + '/panel.crt'], check=True, capture_output=True)
        self.petle = os.path.join(t, 'petle.json')
        self.p = subprocess.Popen([sys.executable, '-B', '-c', START % {'panel': panel, 'tools': os.path.join(KORZEN, 'tools'), 'petle': self.petle, 'plik': plik}], cwd=panel,
                                  env=dict(os.environ, HOME=t, USERPROFILE=t, PANEL_DANE=t + '/dane', PANEL_TAJNE=t + '/tajne', XDG_RUNTIME_DIR=t), stderr=subprocess.PIPE)
        self.addCleanup(self.p.stderr.close)
        self.addCleanup(self.p.wait)
        self.addCleanup(self.p.kill)
        for _ in range(300):
            if self.p.poll() is not None:
                self.fail(self.p.stderr.read().decode('utf-8', 'replace')[-2000:])
            try:
                socket.create_connection(('127.0.0.1', self.port), 1).close()
                return
            except OSError:
                time.sleep(.1)
        self.fail('serwer nie wystartowal')

    def pytaj(self, polaczenie, metoda='GET', sciezka='/', **k):
        polaczenie.request(metoda, sciezka, **k)
        r = polaczenie.getresponse()
        b = r.read()
        polaczenie.close()
        return r, b

    def test_start(self):
        tls = ssl._create_unverified_context()
        https = lambda *a, **k: self.pytaj(http.client.HTTPSConnection('127.0.0.1', self.port, timeout=20, context=tls), *a, **k)
        r, b = https()
        with open(os.path.join(KORZEN, 'panel', 'panel.html'), 'rb') as f:
            self.assertEqual((r.status, b), (200, f.read()))
        self.assertEqual(https('GET', '/api/stan')[0].status, 401)
        self.assertEqual(https('POST', '/api/tagi')[0].status, 403)  # bez tresci, bo serwer odmawia przed jej odczytaniem
        self.assertEqual(https('POST', '/api/tagi', body='{}', headers={'X-Panel': '1'})[0].status, 401)
        r, _ = self.pytaj(http.client.HTTPConnection('127.0.0.1', self.port, timeout=20), sciezka='/api/stan')
        self.assertEqual((r.status, r.getheader('Location')), (302, 'https://127.0.0.1:%d/' % self.port))
        with open(self.petle) as f:
            petle = json.load(f)
        self.assertLessEqual(PETLE, set(petle))
        self.assertEqual(len(petle), len(set(petle)), 'petla uruchomiona dwa razy')


if __name__ == '__main__':
    unittest.main()
