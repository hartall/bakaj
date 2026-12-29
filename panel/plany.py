"""Harmonogramy sieci i mediow. Wzorem SONAR 2.40.1."""
import calendar, csv, datetime, io, os, re, sys, threading, time
import alerty, biblioteka, monitor, narzedzia, skany
from bakaj.core.bledy import Blad
from bakaj.core.sciezki import DANE
from bakaj.storage import jsony
from monitor import blok, konfig, tekst

STAN = os.path.join(DANE, 'plany-stan.json')
PRACE = {'pelny': 'Pełny skan sieci', 'podatnosci': 'Skan podatności', 'duplikaty': 'Szukanie duplikatów filmów'}
DOMYSLNE = {'wl': False, 'co': 'dzien', 'min': 60, 'o': '03:00', 'dni': [0, 1, 2, 3, 4, 5, 6], 'dzien': 1, 'zakresy': '', 'porty': 'popularne',
            'mail': 'znaleziono'}
OSOBNE = {'pelny': {'co': 'tydzien', 'dni': [6]}, 'podatnosci': {'co': 'tydzien', 'dni': [6], 'o': '04:00'}, 'duplikaty': {'co': 'tydzien', 'dni': [6], 'o': '05:00'}}
obudz = threading.Event()
reczne = set()
teraz_ = {'praca': None}


def plan(p, k=None):
    k = k or konfig()
    return {**DOMYSLNE, **OSOBNE[p], **k['plany'].get(p, {})}


def nastepny(p, po):
    """Pierwszy termin po chwili „po” (sekundy)."""
    if p['co'] == 'czas':
        return po + p['min'] * 60
    g, m = map(int, p['o'].split(':'))
    d = datetime.datetime.fromtimestamp(po).replace(hour=g, minute=m, second=0, microsecond=0)
    for i in range(400):
        x = d + datetime.timedelta(days=i)
        if x.timestamp() <= po:
            continue
        if p['co'] == 'tydzien' and x.weekday() not in p['dni']:
            continue
        if p['co'] == 'miesiac' and x.day != min(p['dzien'], calendar.monthrange(x.year, x.month)[1]):
            continue
        return x.timestamp()
    return po + 86400


def stan():
    k, s = konfig(), jsony.wczytaj(STAN, {})
    w = []
    for p, nazwa in PRACE.items():
        x, y = plan(p, k), s.get(p, {})
        w.append(dict(x, id=p, nazwa=nazwa, nastepny=int(nastepny(x, y['od'])) if x['wl'] and y.get('od') else None, ostatnio=y.get('ostatnio'), wynik=y.get('wynik', ''),
                      ok=y.get('ok'), poczta=y.get('mail', ''), trwa=teraz_['praca'] == p, czeka=p in reczne))
    return {'plany': w, 'ping': k['ping'], 'pingi': monitor.PINGI, 'mail': bool(alerty.mail_konfig().get('wl')), 'vlany': k['vlany']}


def zapisz(d):
    p = d.get('id')
    if p not in PRACE:
        raise Blad('Nieznany harmonogram.')
    if d.get('co') not in ('czas', 'dzien', 'tydzien', 'miesiac') or d.get('mail') not in ('znaleziono', 'zawsze', 'nigdy'):
        raise Blad('Nieprawidłowe dane.')
    n = {'wl': d.get('wl') is True, 'co': d['co'], 'mail': d['mail']}
    for pole, od, do, opis in (('min', 5, 10080, 'Co ile minut'), ('dzien', 1, 31, 'Dzień miesiąca')):
        x = d.get(pole, DOMYSLNE[pole])
        if isinstance(x, bool) or not isinstance(x, int) or not od <= x <= do:
            raise Blad('%s: wpisz liczbę od %d do %d.' % (opis, od, do))
        n[pole] = x
    n['o'] = str(d.get('o') or '')
    if not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', n['o']):
        raise Blad('Podaj prawidłową godzinę.')
    n['dni'] = sorted({x for x in d.get('dni') or [] if x in range(7) and not isinstance(x, bool)})
    if n['co'] == 'tydzien' and not n['dni']:
        raise Blad('Wybierz co najmniej jeden dzień tygodnia.')
    n['zakresy'] = tekst(d.get('zakresy'), 400, 'Zakres sieci')
    if n['zakresy']:
        skany.cele(skany.zakresy_z_tekstu(n['zakresy']))
    n['porty'] = d.get('porty') if d.get('porty') in ('popularne', 'tysiac', 'wszystkie') else 'popularne'
    if p == 'podatnosci' and n['co'] == 'czas' and n['min'] < 60:
        raise Blad('Skan podatności najwyżej raz na godzinę.')
    with blok:
        k, s = konfig(), jsony.wczytaj(STAN, {})
        stary = plan(p, k)
        if n['wl'] and any(stary[x] != n[x] for x in ('wl', 'co', 'min', 'o', 'dni', 'dzien')):
            s.setdefault(p, {})['od'] = int(time.time())  # nie nadrabia terminow sprzed wlaczenia
            jsony.zapisz(STAN, s)
        monitor.zmien_konfig(plany=dict(k['plany'], **{p: n}))
    obudz.set()
    return 'Zapisano harmonogram.'


def zapisz_ping(d):
    if d.get('co') not in monitor.PINGI or d.get('prog') not in range(1, 11) or isinstance(d.get('prog'), bool):
        raise Blad('Nieprawidłowe dane.')
    monitor.zmien_konfig(ping={'co': d['co'], 'prog': d['prog']})
    monitor.obudz.set()
    return 'Zapisano, co ile sprawdzać urządzenia.'


def uruchom_teraz(d):
    if d.get('id') not in PRACE:
        raise Blad('Nieznany harmonogram.')
    reczne.add(d['id'])
    obudz.set()
    return 'Uruchamiam. Wynik pojawi się tutaj.'


# ---------- wykonanie ----------
def zaczekaj(nazwa):
    while True:
        z = narzedzia.zadania[nazwa]
        if not z['trwa']:
            break
        time.sleep(1)
    if z['blad']:
        raise Blad(z['blad'])
    if z.get('przerwano'):
        raise Blad('Skan zatrzymano ręcznie.')
    return z


def opis(u):
    return '%s  %s  %s  %s' % (u['ip'], u.get('nazwa') or 'bez nazwy', u.get('mac') or '', u.get('producent') or '')


def arkusz(pola, wiersze):
    f = io.StringIO()
    w = csv.writer(f, delimiter=';')
    w.writerow(pola)
    # znak = + - @ na poczatku komorki to dla Excela formula
    w.writerows([["'" + str(x) if str(x)[:1] in '=+-@\t' and str(x)[:1] else x for x in r] for r in wiersze])
    return f.getvalue()


def odnotuj(typ, klucz, t):
    """Krotki wpis na liscie alertow, bez osobnego maila."""
    with alerty.blok:
        alerty.otworz(klucz, typ, t, None, '', 'W raporcie ze skanu')
        alerty.zamknij(klucz)


def wykonaj(p):
    """(opis wyniku, czy cos znaleziono, tresc maila, zalacznik)"""
    x = plan(p)
    zakresy = skany.zakresy_z_tekstu(x['zakresy'])
    if p == 'pelny':
        skany.start_skan({'zakresy': zakresy})
        w = skany.czytaj(skany.SKANY, zaczekaj('siecskan')['wynik'])
        l = w['urzadzenia']
        nowe, ruch = [u for u in l if u.get('nowe')], [u for u in l if u.get('poprz_ip')]
        for u in nowe:
            odnotuj('siec', 'nowe|' + skany.klucz(u), 'Nowe urządzenie w sieci: %s (%s)' % (u['nazwa'] or u['producent'] or 'bez nazwy', u['ip']))
        t = 'Urządzenia: %d, nowe: %d' % (len(l), len(nowe)) + (', zmieniony adres: %d' % len(ruch) if ruch else '')
        czesci = [('Nowe', nowe), ('Zmieniony adres', ruch), ('Wszystkie', l)]
        tresc = '\n\n'.join('%s:\n%s' % (n, '\n'.join(map(opis, y))) for n, y in czesci if y)
        return t, bool(nowe or ruch), tresc, ('skan-sieci.csv', arkusz(
            ['IP', 'Nazwa', 'MAC', 'Producent', 'Model', 'VLAN', 'Nowe', 'Poprzedni adres'],
            [[u['ip'], u['nazwa'], u['mac'], u['producent'], u['model'], u['vlan'] or '', 'tak' if u.get('nowe') else '', u.get('poprz_ip') or ''] for u in l]))
    if p == 'podatnosci':
        skany.start_podatnosci({'zakresy': zakresy, 'porty': x['porty']})
        w = skany.otworz_podatnosci({'id': zaczekaj('siecskan')['wynik']})
        n = w['licznik']
        zle = [(u, o) for u in w['urzadzenia'] for o in u['otwarte'] if o['poziom'] == skany.WYS and not o['zgoda']]
        t = 'Urządzenia: %d, ryzyko wysokie: %d, średnie: %d' % (len(w['urzadzenia']), n[skany.WYS], n[skany.SRE])
        tresc = '\n'.join('%s (%s): port %d, %s. %s' % (u['nazwa'] or 'bez nazwy', u['ip'], o['port'], o['usluga'], o['rada']) for u, o in zle)
        return t, bool(zle), tresc, ('skan-podatnosci.csv', arkusz(['IP', 'Nazwa', 'Port', 'Usługa', 'Ryzyko', 'Odpowiedź', 'Zaakceptowane'], [
            [u['ip'], u['nazwa'], o['port'], o['usluga'], o['poziom'], o['baner'], o['zgoda']['powod'] if o['zgoda'] else ''] for u in w['urzadzenia'] for o in u['otwarte']]))
    biblioteka.skan('codzienny')
    n = len(biblioteka.stan().get('duplikaty') or [])
    return 'Filmy z duplikatami: %d' % n, bool(n), 'Lista jest w panelu, w zakładce Biblioteka filmów.', None


def ustaw_stan(p, **z):
    with blok:
        s = jsony.wczytaj(STAN, {})
        s.setdefault(p, {}).update(z)
        jsony.zapisz(STAN, s)


def zrob(p, reczny):
    t, x = int(time.time()), plan(p)
    teraz_['praca'] = p
    ustaw_stan(p, od=t)
    try:
        wynik, jest, tresc, zal = wykonaj(p)
        ok = True
    except Blad as e:
        wynik, jest, tresc, zal, ok = str(e), False, '', None, False
    finally:
        teraz_['praca'] = None
    mail = ''
    if x['mail'] == 'zawsze' or x['mail'] == 'znaleziono' and (jest or not ok):
        poszedl = alerty.wyslij_potem('%s: %s' % (PRACE[p], wynik), tresc or wynik, zal if ok else None, lambda s: ustaw_stan(p, mail=s))
        mail = 'Wysyłanie' if poszedl else 'Wyłączony'
    ustaw_stan(p, ostatnio=int(time.time()), wynik=wynik, ok=ok, mail=mail)


def petla():
    with alerty.blok:  # do 1.48.0 panel szukal obcych serwerow DHCP; nikt juz nie zakonczy takiego alertu
        for k in [k for k in alerty.aktywne if k.startswith('dhcp|')]:
            alerty.zamknij(k)
    time.sleep(20)
    while True:
        obudz.clear()
        for p in PRACE:
            try:
                reczny = p in reczne
                x, s = plan(p), jsony.wczytaj(STAN, {}).get(p, {})
                if not reczny:
                    if not x['wl']:
                        continue
                    if not s.get('od'):
                        ustaw_stan(p, od=int(time.time()))
                        continue
                    if time.time() < nastepny(x, s['od']):
                        continue
                if p in ('pelny', 'podatnosci') and narzedzia.zadania.get('siecskan', {}).get('trwa'):
                    continue  # poczeka, az skonczy sie inny skan
                reczne.discard(p)
                zrob(p, reczny)
            except Exception as e:
                print('harmonogram %s: %r' % (p, e), file=sys.stderr, flush=True)
                ustaw_stan(p, ostatnio=int(time.time()), wynik='Nieoczekiwany błąd: %s' % type(e).__name__, ok=False, mail='')
        obudz.wait(20)


GET = {'/api/plany': stan}
POST = {'/api/plan': zapisz, '/api/plan-ping': zapisz_ping, '/api/plan-teraz': uruchom_teraz}
