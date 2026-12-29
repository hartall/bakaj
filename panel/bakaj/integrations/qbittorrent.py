"""Polaczenie z qBittorrentem. Haslo jest tylko w pamieci."""
import http.cookiejar, time, urllib.error, urllib.parse, urllib.request
from bakaj.core.bledy import Blad

ADRES = 'http://127.0.0.1:8080'


class QBit:
    def __init__(self, login, haslo):
        self.dane = {'username': login, 'password': haslo}
        self.zaloguj()

    def _wyslij(self, sciezka, dane=None):
        r = urllib.request.Request(ADRES + '/api/v2/' + sciezka, headers={'Referer': ADRES},
                                   data=None if dane is None else urllib.parse.urlencode(dane).encode())
        with self.o.open(r, timeout=15) as w:
            return w.read().decode('utf-8', 'replace')

    def zaloguj(self):
        self.o = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                             urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        try:
            ok = self._wyslij('auth/login', self.dane).strip() != 'Fails.'
        except urllib.error.HTTPError as e:
            if e.code == 403:
                raise Blad('qBittorrent zablokował logowanie po wielu błędnych próbach. Spróbuj za godzinę.')
            if e.code >= 500:
                raise Blad('qBittorrent nie odpowiada.')
            ok = False
        except OSError:
            raise Blad('qBittorrent nie odpowiada.')
        if not ok:
            raise Blad('Zły login lub hasło qBittorrenta.')

    def __call__(self, sciezka, dane=None):
        try:
            try:
                return self._wyslij(sciezka, dane)
            except urllib.error.HTTPError as e:
                if e.code not in (401, 403):
                    raise
                self.zaloguj()
                return self._wyslij(sciezka, dane)
        except urllib.error.HTTPError as e:
            raise Blad('qBittorrent zwrócił błąd %d.' % e.code)
        except OSError:
            raise Blad('qBittorrent nie odpowiada.')

    def restart(self):
        self('app/shutdown', {})
        time.sleep(3)
        for _ in range(45):
            try:
                self.zaloguj()
                return
            except Blad:
                time.sleep(2)
        raise Blad('Zapisano, ale qBittorrent nie wrócił po restarcie.')
