"""Kto jest zalogowany. Zwykle logowanie jest tylko w pamieci (12 godzin), zapamietane obsluguje urzadzenia.py."""
import re, secrets, time
import aktywnosc, urzadzenia
from bakaj.core.bledy import Blad
from bakaj.integrations.qbittorrent import QBit

SESJA_S = 12 * 3600
zwykle = {}  # {ciasteczko: (polaczenie z qBittorrentem, do kiedy)}


def znajdz(ciasteczka, ip):
    """Polaczenie z qBittorrentem zalogowanej osoby albo None."""
    m = re.search(r'(?:^|;\s*)panel=([\w-]+)', ciasteczka)
    s = zwykle.get(m[1]) if m else None
    if s and s[1] > time.time():
        return s[0]
    return urzadzenia.sesja(ciasteczka, ip, QBit)


def zaloguj(d, ip, przegladarka):
    """Zwraca tresc naglowka Set-Cookie."""
    login, haslo = str(d.get('login', '')), str(d.get('haslo', ''))
    try:
        qb = QBit(login, haslo)
    except Blad as e:
        if 'nie odpowiada' not in str(e):
            aktywnosc.zapisz_panel(ip, False)
        raise
    aktywnosc.zapisz_panel(ip, True)
    for k in [k for k, v in list(zwykle.items()) if v[1] < time.time()]:
        zwykle.pop(k, None)
    if d.get('pamietaj') is True:
        return urzadzenia.ciastko(urzadzenia.dodaj(login, haslo, przegladarka, ip, qb))
    t = secrets.token_urlsafe(32)
    zwykle[t] = (qb, time.time() + SESJA_S)
    return 'panel=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=%d' % (t, SESJA_S)


def wyloguj(qb, ciasteczka):
    """Zwraca tresc naglowka Set-Cookie, ktory kasuje zapamietane logowanie."""
    for k in [k for k, v in list(zwykle.items()) if v[0] is qb]:
        zwykle.pop(k, None)
    to = urzadzenia.rozpoznaj(ciasteczka)[0]
    if to:
        urzadzenia.usun(to)
    return urzadzenia.ciastko('', 0)


def usun_urzadzenie(qb, d, ciasteczka):
    ok = urzadzenia.usun_z_listy(d, ciasteczka)
    if d.get('inne') is True:
        for k in [k for k, v in list(zwykle.items()) if v[0] is not qb]:
            zwykle.pop(k, None)
    return ok


def sprawdz_haslo(qb, d):
    """Ponowne haslo przed zmianami, ktorych nie da sie latwo cofnac."""
    if not isinstance(d.get('haslo'), str) or not d['haslo']:
        raise Blad('Wpisz hasło, którym logujesz się do panelu.')
    try:
        QBit(qb.dane['username'], d['haslo'])
    except Blad as e:
        raise Blad('Złe hasło do panelu.' if 'Zły login' in str(e) else str(e))


def polaczenia():
    """Polaczenia osob, ktore sa teraz zalogowane do panelu."""
    pamietane = urzadzenia.wczytaj()
    return [v[0] for v in list(zwykle.values()) if v[1] > time.time()] + [q for k, (q, do) in list(urzadzenia.zywe.items()) if do is None and k in pamietane]
