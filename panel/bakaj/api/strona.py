"""Obsluga jednego zadania: skad przyszlo, kto jest zalogowany, jaki adres i jaka odpowiedz."""
import functools, http.server, ipaddress, json, os, sys
import biblioteka, jezyk, jf, kino, kopia, profile_tv
from bakaj.api import sesje, trasy
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import PANEL

HTML = os.path.join(PANEL, 'panel.html')
OBRAZKI = {'/assets/' + n for n in ('bakaj-logo-v5.svg', 'bakaj-logo-v4.webp', 'bakaj-logo-v3.png', 'vice-city-background.webp', 'classic-cinema-background.webp', 'kafelek-kina.webp',
                                    'kafelek-platformy.webp', 'kafelek-kategorie.webp', 'kafelek-lista-zyczen.webp', 'ex-torrenty-logo.webp')}
FILMY = {'/assets/bakaj-intro-v2.mp4'}
KROJE = {'/assets/%s-%s.woff2' % (k, z) for k in ('inter', 'jakarta') for z in ('latin', 'latin-ext')}


def _plik(p):
    with open(p, 'rb') as f:
        return f.read()


class Strona(http.server.BaseHTTPRequestHandler):
    timeout = 30
    protocol_version = 'HTTP/1.0'

    def log_message(self, *a):
        pass

    @property
    def ciasteczka(self):
        return self.headers.get('Cookie', '')

    @functools.cached_property
    def qb(self):  # serwer tworzy osobny obiekt dla kazdego zadania
        return self.sesja()

    @property
    def telewizor(self):
        return ipaddress.ip_address(self.client_address[0]).is_loopback

    def sesja(self):
        return sesje.znajdz(self.ciasteczka, self.client_address[0])

    def odpowiedz(self, kod, dane, typ='application/json', **nagl):
        if not isinstance(dane, bytes) and jezyk.angielski(self.ciasteczka):
            dane = jezyk.dane(dane)
        b = dane if isinstance(dane, bytes) else json.dumps(dane, ensure_ascii=False).encode('utf-8', 'replace')
        self.send_response(kod)
        for k, v in dict({'Content-Type': typ + '; charset=utf-8', 'Content-Length': len(b), 'Cache-Control': 'no-store',
                          'X-Frame-Options': 'DENY', 'X-Content-Type-Options': 'nosniff'},
                         **{k.replace('_', '-'): v for k, v in nagl.items()}).items():
            if k.lower() == 'set-cookie' and '; secure' not in str(v).lower():
                v = str(v) + '; Secure'
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(b)

    def nie_ma(self):
        self.odpowiedz(404, {'blad': 'Nie ma takiej strony.'})

    def nie_tutaj(self):
        self.odpowiedz(403, {'blad': 'Filmy odtwarza tylko telewizor.'})

    def wolno(self, p):
        """Na telewizorze wlacza konto wybranego profilu i sprawdza, czy ten profil moze uzyc adresu."""
        if not self.telewizor:
            return True
        moze = p in trasy.DZIECKO if self.command == 'POST' else p in trasy.DZIECKO_GET or p.startswith(('/api/jf-v/', '/api/plakat/'))
        if not moze and profile_tv.ograniczony():
            self.odpowiedz(403, {'blad': 'Ten profil ma dostęp tylko do biblioteki.'})
            return False
        profile_tv.wlacz()
        return True

    def bez_logowania(self):
        self.odpowiedz(401, {'blad': 'Zaloguj się.'})

    def obsluz(self, metoda):
        if not ipaddress.ip_address(self.client_address[0]).is_private:
            return self.odpowiedz(403, {'blad': 'Tylko sieć domowa.'})
        try:
            metoda()
        except (Blad, kopia.Zla) as e:
            self.odpowiedz(400, {'blad': str(e)})
        except (BrokenPipeError, ConnectionError, TimeoutError):
            pass
        except Exception as e:
            print('blad: %r' % e, file=sys.stderr, flush=True)
            self.odpowiedz(500, {'blad': 'Nieoczekiwany błąd panelu.'})

    def do_GET(self):
        self.obsluz(self.get)

    def do_POST(self):
        self.obsluz(self.post)

    def get(self):
        p = self.path
        if p == '/':
            return self.odpowiedz(200, jezyk.strona(HTML) if jezyk.angielski(self.ciasteczka) else _plik(HTML), 'text/html')
        if p in FILMY or p in OBRAZKI or p in KROJE:
            return self.odpowiedz(200, _plik(os.path.join(PANEL, 'assets', p[8:])), ('video/' if p in FILMY else 'font/' if p in KROJE else 'image/') + p.rsplit('.', 1)[1].replace('svg', 'svg+xml'), Cache_Control='max-age=86400')
        strumien, plakat = p.startswith('/api/jf-v/'), p.startswith('/api/plakat/')
        if not (strumien or plakat or p in trasy.GET or p in trasy.GET_Z):
            return self.nie_ma()
        if not self.qb:
            return self.bez_logowania()
        if not self.wolno(p):
            return
        if strumien:
            return jf.strumien(self)
        if plakat:
            return self.odpowiedz(200, kino.plakat(p[17:]) if p.startswith('/api/plakat/tmdb-') else biblioteka.plakat(p[12:]),
                                  'image/png' if p.endswith('.png') else 'image/jpeg', Cache_Control='private, max-age=86400')
        self.wynik(trasy.GET[p]() if p in trasy.GET else trasy.GET_Z[p](self))

    def wynik(self, w, klucz=None):
        if isinstance(w, trasy.Gotowa):
            return self.odpowiedz(200, w.dane, w.typ, **w.naglowki)
        self.odpowiedz(200, {klucz: w} if klucz else w)

    def post(self):
        p = self.path
        if self.headers.get('X-Panel') != '1':
            return self.odpowiedz(403, {'blad': 'Niedozwolone żądanie.'})
        n = int(self.headers.get('Content-Length') or 0)
        if not 0 <= n <= (trasy.ROZMIAR[p] if p in trasy.ROZMIAR and self.qb else 65536):
            return self.odpowiedz(413, {'blad': 'Za dużo danych.'})
        try:
            d = json.loads(self.rfile.read(n) or b'{}')
            assert isinstance(d, dict)
        except (ValueError, AssertionError):
            raise Blad('Nieprawidłowe dane.')
        if p == '/api/login':
            return self.odpowiedz(200, {'ok': 'Zalogowano.'}, Set_Cookie=sesje.zaloguj(d, self.client_address[0], self.headers.get('User-Agent', '')))
        if not self.qb:
            return self.bez_logowania()
        if p in trasy.TYLKO_TELEWIZOR and not self.telewizor:
            return self.nie_tutaj()
        if not self.wolno(p):
            return
        if p in trasy.POST_Z:
            self.wynik(trasy.POST_Z[p](self, d), 'ok')
        elif p in trasy.POST:
            self.wynik(trasy.POST[p](d), 'ok')
        else:
            self.nie_ma()
