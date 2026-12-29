"""Polaczenia HTTP z kluczami i z siecia domowa."""
import urllib.request


class BezPrzekierowan(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):  # klucz ani haslo nie moze trafic pod inny adres
        return None


def lokalne(*dodatki):
    """Do urzadzen w sieci domowej: bez serwera posredniczacego i bez przekierowan."""
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), BezPrzekierowan(), *dodatki)
