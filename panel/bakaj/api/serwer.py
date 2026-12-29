"""Serwer HTTPS. Na tym samym porcie odpowiada tez na http://, ale tylko przekierowaniem."""
import http.server, os, socket, ssl
from bakaj.api.przekierowanie import Przekierowanie, ustaw

CERTYFIKAT = os.path.expanduser('~/.config/media-panel/tls8090')


class Serwer(http.server.ThreadingHTTPServer):
    def __init__(self, port, strona):
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.minimum_version = ssl.TLSVersion.TLSv1_2
        self.tls.load_cert_chain(CERTYFIKAT + '/panel.crt', CERTYFIKAT + '/panel.key')
        super().__init__(('0.0.0.0', port), strona)

    def finish_request(self, sock, addr):
        sock.settimeout(6)
        try:
            pierwszy = sock.recv(1, socket.MSG_PEEK)
            if pierwszy == b'\x16':  # poczatek polaczenia TLS
                with self.tls.wrap_socket(sock, server_side=True) as s:
                    s.settimeout(30)
                    super().finish_request(s, addr)
            elif pierwszy in (b'G', b'H') and ustaw({}):
                Przekierowanie(sock, addr, self)
        except (ssl.SSLError, ConnectionError, TimeoutError):
            pass
