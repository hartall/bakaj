"""Stary adres http:// na tym samym porcie odsyla na https://. Mozna to wylaczyc w ustawieniach."""
import http.server, ipaddress, os
from bakaj.core.bledy import Blad

WYLACZONE = os.path.expanduser('~/.config/media-panel/redirect-off')


def ustaw(d):
    """Zmienia ustawienie, gdy w d jest enabled. Zwraca, czy przekierowanie dziala."""
    if 'enabled' in d:
        if type(d['enabled']) is not bool:
            raise Blad('Nieprawidłowa opcja.')
        if d['enabled']:
            try:
                os.unlink(WYLACZONE)
            except FileNotFoundError:
                pass
        else:
            with open(WYLACZONE, 'a'):
                pass
    return not os.path.exists(WYLACZONE)


class Przekierowanie(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send_error(self, *a, **k):
        self.close_connection = True

    def do_GET(self):
        if not ipaddress.ip_address(self.client_address[0]).is_private or not ustaw({}):
            return
        host = self.connection.getsockname()[0]
        self.send_response(302)
        self.send_header('Location', 'https://%s:%d/' % (host, self.server.server_port))
        self.send_header('Content-Length', '0')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Connection', 'close')
        self.end_headers()

    do_HEAD = do_GET
